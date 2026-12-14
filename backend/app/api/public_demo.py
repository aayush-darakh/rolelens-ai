import logging
import os
from collections import deque
from hmac import compare_digest
from re import fullmatch
from threading import BoundedSemaphore
from time import monotonic
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from langchain_core.messages import HumanMessage
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.agent.config import GROQ_BASE_URL, GROQ_MODEL, get_agent_settings
from app.agent.graph import build_graph
from app.agent.service import get_chat_model
from app.agent.state import AgentTurn
from app.agent.tools import ToolContext, build_tools
from app.api import DatabaseSession
from app.api.account_auth import AUTH_PATHS, accepts_service_request, valid_service_body_size
from app.api.jobs import _search_errors
from app.core.config import PUBLIC_DATABASE, PUBLIC_READER, get_settings
from app.db.session import get_engine
from app.schemas.constraints import InvalidHardConstraints
from app.schemas.personalized import PersonalizedSearchRequest, RecommendationQuery
from app.services import personalized_service, profile_service

router = APIRouter(prefix="/api/demo")
logger = logging.getLogger(__name__)
_inference = BoundedSemaphore(1)
_model_requests: deque[float] = deque()
_public_prompt = (
    "Use exactly one of the three supplied tools to search synthetic jobs, read the fictional profile, "
    "or explain a job explicitly identified by UUID. For remote or internship searches keep those terms "
    "in the query. For a request to change data, do not call a tool. Never invent a UUID."
)

_database_error_reasons = {
    "42501": "insufficient_privilege",
    "3D000": "database_missing",
    "42P01": "table_missing",
    "57014": "query_cancelled",
}
_connection_error_markers = {
    "tls_verification_failed": (
        "certificate verify failed", "certificate verification failed", "root certificate", "server certificate",
    ),
    "tls_connection_failed": ("ssl error", "tls error", "ssl was required"),
    "authentication_failed": ("password authentication failed", "no password supplied", "no pg_hba.conf entry"),
    "dns_failed": ("could not translate host name", "name or service not known", "name resolution"),
    "connection_timed_out": ("timeout expired", "connection timeout", "timed out"),
}


def _database_error_details(error: SQLAlchemyError, stage: str) -> tuple[str, str | None]:
    driver_error = error.orig if isinstance(error, DBAPIError) else None
    sqlstate = getattr(driver_error, "sqlstate", None)
    if isinstance(sqlstate, str) and fullmatch(r"[0-9A-Z]{5}", sqlstate):
        if sqlstate.startswith("28"):
            return "authentication_failed", sqlstate
        if sqlstate.startswith("08"):
            return "connection_failed", sqlstate
        return _database_error_reasons.get(sqlstate, "postgres_error"), sqlstate

    if stage == "connect":
        # libpq can fail before receiving a PostgreSQL SQLSTATE. Use its text
        # only to select a fixed description, and never emit the text itself.
        message = str(driver_error).casefold()
        for reason, markers in _connection_error_markers.items():
            if any(marker in message for marker in markers):
                return reason, None
        return "connection_failed", None
    return "sql_error", None


def _token() -> bytes:
    return os.environ.get("ROLELENS_DEMO_SERVICE_TOKEN", "").encode()


def accepts_guest_request(request: Request) -> bool:
    token = _token()
    return len(token) >= 32 and compare_digest(request.headers.get("x-rolelens-demo-token", "").encode(), token)


async def authenticate(request: Request, call_next):
    if request.url.path == "/api/health" and request.method == "GET":
        return await call_next(request)
    if request.url.path in AUTH_PATHS:
        if request.method == "POST" and accepts_service_request(request):
            if not valid_service_body_size(request):
                return JSONResponse({"detail": "Invalid request size"}, status_code=413)
            return await call_next(request)
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if not accepts_guest_request(request):
        return JSONResponse({"detail": "Not found"}, status_code=404)
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if not length.isascii() or not length.isdecimal() or len(length) > 4 or int(length) > 8192:
            return JSONResponse({"detail": "Request body is too large or missing its length"}, status_code=413)
    return await call_next(request)


def check_database() -> None:
    profile_id = get_agent_settings().demo_profile_id
    if len(_token()) < 32 or profile_id is None:
        raise RuntimeError("Public demo requires a service token and a fictional profile UUID.")
    settings = get_settings()
    if (settings.postgres_db, settings.postgres_user) != (PUBLIC_DATABASE, PUBLIC_READER):
        raise RuntimeError("Public demo requires the dedicated database and reader role.")
    stage = "connect"
    try:
        with get_engine().connect() as connection:
            stage = "reader_grants"
            read_only = connection.scalar(text("""
                SELECT current_user = 'rolelens_demo_reader' AND current_database() = 'rolelens_demo'
                    AND current_setting('transaction_read_only') = 'on'
                    AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
                    AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member = pg_roles.oid)
                    AND NOT has_database_privilege(current_database(), 'CREATE,TEMPORARY')
                    AND NOT has_schema_privilege('public', 'CREATE')
                    AND NOT has_table_privilege('public.jobs', 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')
                    AND NOT has_table_privilege('public.user_profiles', 'INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')
                    AND NOT has_table_privilege('public.preference_events', 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER')
                    AND row_security_active('public.jobs') AND row_security_active('public.user_profiles')
                FROM pg_roles WHERE rolname = current_user
            """))
            stage = "profile_isolation"
            profiles = connection.scalars(text("SELECT id FROM public.user_profiles LIMIT 2")).all()
    except SQLAlchemyError as error:
        reason, sqlstate = _database_error_details(error, stage)
        logger.error(
            "Public demo database startup failed: stage=%s reason=%s sqlstate=%s",
            stage, reason, sqlstate or "-",
        )
        raise RuntimeError("Public demo could not verify its database permissions.") from None

    if not read_only or profiles != [profile_id]:
        logger.error(
            "Public demo database startup failed: stage=%s reason=check_failed",
            "profile_isolation" if read_only else "reader_grants",
        )
        raise RuntimeError("Public demo database grants or profile isolation are invalid.")


def _profile_id() -> UUID:
    profile = get_agent_settings().demo_profile_id
    if profile is None:
        raise HTTPException(503, "Public demo profile unavailable")
    return profile


@router.get("/profile")
def profile_snapshot(request: Request, db: DatabaseSession):
    if request.query_params:
        raise HTTPException(422, "This route uses a fixed profile")
    profile = profile_service.get_profile(db, _profile_id())
    if profile is None:
        raise HTTPException(503, "Public demo profile unavailable")
    reply = profile.model_dump(exclude={"id", "created_at", "updated_at"})
    reply["constraints"] = {key: value for key, value in profile.constraints.items()
                            if key in {"hard_constraints", "employment_types"}}
    return reply


@router.post("/recommendations")
def recommendations(payload: RecommendationQuery, request: Request, db: DatabaseSession):
    if request.query_params:
        raise HTTPException(422, "Send search options in the request body")
    if not _inference.acquire(blocking=False):
        raise HTTPException(429, "The demo is busy. Try again shortly.")
    try:
        with _search_errors():
            result = personalized_service.search_personalized(
                db, PersonalizedSearchRequest(profile_id=_profile_id(), **payload.model_dump()), synthetic_only=True,
            )
    except InvalidHardConstraints:
        raise HTTPException(503, "Public demo profile unavailable") from None
    finally:
        _inference.release()
    if result is None:
        raise HTTPException(503, "Public demo profile unavailable")
    return result.model_dump(exclude={"profile_id"})


class PublicMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]+$")]


@router.post("/chat")
def chat(payload: PublicMessage, request: Request):
    if request.query_params:
        raise HTTPException(422, "This route accepts only a message")
    if not _inference.acquire(blocking=False):
        raise HTTPException(429, "The demo is busy. Try again shortly.")
    try:
        now = monotonic()
        while _model_requests and _model_requests[0] <= now - 86400:
            _model_requests.popleft()
        if len(_model_requests) >= 60 or sum(value > now - 60 for value in _model_requests) >= 6:
            raise HTTPException(429, "AI demo limit reached. Guided Mode is available.")
        settings = get_agent_settings()
        if settings.endpoint != GROQ_BASE_URL or settings.selected_model not in {GROQ_MODEL, "openai/gpt-oss-20b"}:
            raise HTTPException(503, "AI Conversation Mode is unavailable. Try Guided Mode.")
        _model_requests.append(now)
        turn = AgentTurn()
        context = ToolContext(_profile_id(), payload.message, sessionmaker(bind=get_engine()), read_only=True)
        try:
            with tracing_context(enabled=False):
                model = get_chat_model(settings)
                if model is None:
                    raise RuntimeError("Missing demo provider credentials")
                graph = build_graph(model, build_tools(context), max_tool_rounds=1, system_prompt=_public_prompt)
                graph.invoke({"messages": [HumanMessage(content=payload.message)], "turn_complete": False},
                             context=turn, config={"recursion_limit": 6})
        except Exception:
            raise HTTPException(503, "AI Conversation Mode is unavailable. Try Guided Mode.") from None
        reply = turn.reply
        if reply is None:
            raise HTTPException(503, "AI Conversation Mode is unavailable. Try Guided Mode.")
        if reply.error and reply.error.code == "model_rate_limited":
            raise HTTPException(429, reply.error.message)
        return reply.model_dump(exclude={"profile", "conversation_id"})
    finally:
        _inference.release()
