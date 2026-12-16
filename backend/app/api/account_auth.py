import os
from datetime import UTC, date, datetime
from functools import lru_cache
from hmac import compare_digest
from re import fullmatch
from typing import Annotated, Literal
from unicodedata import category
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator
from sqlalchemy import create_engine, delete, func, insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, SQLAlchemyError

from app.core.config import authentication_enabled, get_settings
from app.models import AuthSession, UserAccount

GOOGLE_ISSUER = "https://accounts.google.com"
AUTH_PREFIX = "/api/auth/internal"
CANDIDATE_PREFIX = f"{AUTH_PREFIX}/candidate"
ADMIN_PREFIX = f"{AUTH_PREFIX}/admin"
_BODY_LIMITS = {
    f"{AUTH_PREFIX}/account/details/update": 2048,
    f"{ADMIN_PREFIX}/job-create": 150_000,
    f"{ADMIN_PREFIX}/job-edit": 150_000,
    f"{CANDIDATE_PREFIX}/applications/create": 29_000,
    f"{CANDIDATE_PREFIX}/applications/edit": 29_000,
    f"{CANDIDATE_PREFIX}/bookmarks/status": 4096,
    f"{CANDIDATE_PREFIX}/profile/update": 600_128,
    f"{CANDIDATE_PREFIX}/recommendations": 8_320,
    f"{CANDIDATE_PREFIX}/assistant/chat": 8_320,
    f"{CANDIDATE_PREFIX}/assistant/rename": 4_096,
}
AUTH_PATHS = frozenset(
    f"{AUTH_PREFIX}/{action}" for action in (
        "register", "session", "revoke", "access/candidate", "access/admin",
        "account/details", "account/details/update",
        "candidate/profile", "candidate/profile/update", "candidate/history", "candidate/recommendations",
        "candidate/account-delete",
        "candidate/assistant/list", "candidate/assistant/history", "candidate/assistant/chat",
        "candidate/assistant/rename", "candidate/assistant/delete",
        "candidate/bookmarks/save", "candidate/bookmarks/remove", "candidate/bookmarks/list", "candidate/bookmarks/status",
        "candidate/applications/create", "candidate/applications/list", "candidate/applications/edit",
        "candidate/applications/delete", "candidate/applications/stats",
        "admin/overview", "admin/accounts", "admin/account-status", "admin/jobs",
        "admin/job-create", "admin/job-edit", "admin/job-status", "admin/job-embed", "admin/audit",
    )
)


def accepts_service_request(request: Request) -> bool:
    secret = os.environ.get("ROLELENS_AUTH_SERVICE_TOKEN", "")
    if not authentication_enabled() or not fullmatch(r"[a-f0-9]{64}", secret) or (
        secret == os.environ.get("ROLELENS_DEMO_SERVICE_TOKEN", "").strip()
    ):
        return False
    return compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {secret}".encode())


def valid_service_body_size(request: Request) -> bool:
    length = request.headers.get("content-length", "")
    return bool(fullmatch(r"[0-9]{1,6}", length)) and int(length) <= _BODY_LIMITS.get(request.url.path, 1024)


def require_service(request: Request) -> None:
    if not accepts_service_request(request):
        raise HTTPException(404, "Not found")
    if not valid_service_body_size(request):
        raise HTTPException(413, "Invalid request size")


router = APIRouter(prefix=AUTH_PREFIX, include_in_schema=False, dependencies=[Depends(require_service)])


@lru_cache(maxsize=1)
def _auth_engine():
    password = os.environ.get("ROLELENS_AUTH_DB_PASSWORD")
    if not password:
        raise HTTPException(503, "Authentication database unavailable")
    url = get_settings().database_url.set(username="rolelens_account_auth", password=password)
    return create_engine(
        url, pool_pre_ping=True, pool_size=2, max_overflow=0, pool_timeout=4, hide_parameters=True,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000"},
    )


class GoogleIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    issuer: Literal["https://accounts.google.com"]
    subject: Annotated[str, StringConstraints(min_length=1, max_length=255, pattern=r"^[!-~]+$")]


class SessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session_id: UUID


class AccountSession(BaseModel):
    account_id: UUID
    role: Literal["candidate", "admin"]
    session_id: UUID
    expires_at: datetime


class PersonalDetails(BaseModel):
    model_config = ConfigDict(extra="forbid")
    first_name: str | None
    surname: str | None
    birthdate: date | None

    @field_validator("first_name", "surname")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        name = value.strip()
        if len(name) > 80 or any(category(character) in {"Cc", "Cs"} for character in name):
            raise ValueError("Enter a name of up to 80 characters without control characters.")
        return name or None

    @field_validator("birthdate", mode="before")
    @classmethod
    def validate_birthdate(cls, value: object) -> date | None:
        if value is None:
            return None
        if not isinstance(value, str) or not fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Enter a valid date in YYYY-MM-DD format.")
        birthdate = date.fromisoformat(value)
        if birthdate > datetime.now(UTC).date():
            raise ValueError("Date of birth cannot be in the future.")
        return birthdate


class DetailsUpdate(SessionRequest):
    details: PersonalDetails


class OwnAccountDetails(BaseModel):
    registered_at: datetime
    has_details: bool
    first_name: str | None
    surname: str | None
    birthdate: date | None


@router.post("/account/details", response_model=OwnAccountDetails)
def read_details(request: SessionRequest):
    try:
        with _auth_engine().connect() as db:
            row = db.execute(text("SELECT * FROM rolelens_private.read_account_details(:session)"),
                             {"session": request.session_id}).mappings().one_or_none()
    except SQLAlchemyError:
        raise HTTPException(503, "Account settings unavailable") from None
    if row is None:
        raise HTTPException(401, "Session unavailable")
    return OwnAccountDetails.model_validate(row)


@router.post("/account/details/update", status_code=204)
def write_details(request: DetailsUpdate) -> None:
    try:
        with _auth_engine().begin() as db:
            updated = db.scalar(text(
                "SELECT rolelens_private.write_account_details(:session, :first_name, :surname, :birthdate)"
            ), {"session": request.session_id, **request.details.model_dump()})
            if not updated:
                raise HTTPException(401, "Session unavailable")
    except SQLAlchemyError:
        raise HTTPException(503, "Account settings unavailable") from None


@router.post("/register", response_model=AccountSession)
def register(identity: GoogleIdentity):
    try:
        with _auth_engine().begin() as db:
            db.execute(pg_insert(UserAccount).values(google_subject=identity.subject).on_conflict_do_nothing(
                index_elements=[UserAccount.google_subject],
            ))
            account = db.execute(select(UserAccount.id, UserAccount.role, UserAccount.status).where(
                UserAccount.google_subject == identity.subject,
            )).one()
            if account.status != "active":
                raise HTTPException(403, "Account unavailable")
            db.execute(delete(AuthSession).where(AuthSession.expires_at <= func.now()))
            session = db.execute(insert(AuthSession).values(
                account_id=account.id, expires_at=func.now() + text("interval '8 hours'"),
            ).returning(AuthSession.id, AuthSession.expires_at)).one()
            return AccountSession(account_id=account.id, role=account.role, session_id=session.id,
                                  expires_at=session.expires_at)
    except DBAPIError as error:
        if getattr(error.orig, "sqlstate", None) == "RL001":
            raise HTTPException(403, "Account unavailable") from None
        raise HTTPException(503, "Authentication database unavailable") from None
    except SQLAlchemyError:
        raise HTTPException(503, "Authentication database unavailable") from None


@router.post("/session", response_model=AccountSession)
def session(request: SessionRequest):
    return active_session(request.session_id)


def active_session(session_id: UUID) -> AccountSession:
    try:
        with _auth_engine().connect() as db:
            row = db.execute(select(
                AuthSession.account_id, UserAccount.role, AuthSession.id.label("session_id"), AuthSession.expires_at,
            ).join(UserAccount, UserAccount.id == AuthSession.account_id).where(
                AuthSession.id == session_id,
                AuthSession.expires_at > func.now(),
                UserAccount.status == "active",
            )).mappings().one_or_none()
    except SQLAlchemyError:
        raise HTTPException(503, "Authentication database unavailable") from None
    if row is None:
        raise HTTPException(401, "Session unavailable")
    return AccountSession.model_validate(row)


@router.post("/revoke", status_code=204)
def revoke(request: SessionRequest) -> None:
    try:
        with _auth_engine().begin() as db:
            db.execute(delete(AuthSession).where(AuthSession.id == request.session_id))
    except SQLAlchemyError:
        raise HTTPException(503, "Authentication database unavailable") from None
