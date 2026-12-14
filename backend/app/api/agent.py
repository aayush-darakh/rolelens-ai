from contextlib import nullcontext
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.agent import service
from app.agent.checkpoint import CheckpointStore, CheckpointUnavailable, ConversationBusy
from app.agent.config import AgentSettings, get_agent_settings
from app.agent.history import ConversationIncomplete, ConversationNotFound, completed_messages, display_messages
from app.agent.limits import admit_turn
from app.agent.responses import error_response
from app.agent.tools import ToolContext
from app.api import DatabaseSession
from app.core.config import authentication_enabled
from app.models import UserProfile
from app.schemas.agent import AgentChatRequest, AgentChatResponse, AgentErrorCode, ConversationHistory

router = APIRouter(prefix="/api/agent", tags=["agent"])
_UNAVAILABLE = status.HTTP_503_SERVICE_UNAVAILABLE


def _authorize(profile_id: UUID, db: DatabaseSession) -> AgentSettings:
    try:
        settings = get_agent_settings()
    except (SettingsError, ValidationError):
        raise HTTPException(_UNAVAILABLE, detail="The local agent configuration is invalid.") from None
    if settings.demo_profile_id is None:
        raise HTTPException(_UNAVAILABLE, detail="Configure a fixed local demo profile.")
    if profile_id != settings.demo_profile_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Profile not found")
    with db.begin():
        exists = db.scalar(select(UserProfile.id).where(
            UserProfile.id == profile_id, UserProfile.account_id.is_(None),
        )) is not None
    if not exists:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return settings


def _store(request: Request) -> CheckpointStore:
    store = getattr(request.app.state, "checkpoint_store", None)
    if store is None:
        raise CheckpointUnavailable
    return store


def _conversation_error(
    exc: ConversationBusy | ConversationIncomplete | CheckpointUnavailable,
) -> tuple[int, AgentErrorCode, str]:
    if isinstance(exc, ConversationBusy):
        return status.HTTP_409_CONFLICT, "conversation_busy", "Another request is using this conversation."
    if isinstance(exc, ConversationIncomplete):
        return status.HTTP_409_CONFLICT, "conversation_incomplete", (
            "This conversation has an incomplete or unreadable turn. Start a new conversation."
        )
    return _UNAVAILABLE, "checkpoint_unavailable", "The conversation database is unavailable."


@router.post(
    "/chat",
    response_model=AgentChatResponse,
    responses={409: {"model": AgentChatResponse}, 503: {"model": AgentChatResponse}},
    description="Local demo only. Public use requires authentication and profile authorization.",
)
def chat(
    payload: AgentChatRequest, db: DatabaseSession, request: Request, response: Response
) -> AgentChatResponse:
    try:
        settings = _authorize(payload.profile_id, db)
    except HTTPException as exc:
        if exc.status_code != _UNAVAILABLE:
            raise
        response.status_code = _UNAVAILABLE
        return error_response("agent_not_configured", exc.detail)
    except SQLAlchemyError:
        response.status_code = _UNAVAILABLE
        return error_response("tool_unavailable", "The profile database is unavailable.")

    profile_id = payload.profile_id
    conversation_id = payload.conversation_id or uuid4()
    sessions = sessionmaker(bind=db.get_bind(), join_transaction_mode="create_savepoint")
    try:
        with _store(request).conversation(profile_id, conversation_id) as thread:
            history = completed_messages(thread) if payload.conversation_id is not None else []
            with admit_turn() if authentication_enabled() else nullcontext():
                result = service.run_agent(
                    ToolContext(profile_id, payload.message, sessions, read_only=authentication_enabled()),
                    settings, thread, history,
                )
    except ConversationNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Conversation not found") from None
    except (ConversationBusy, ConversationIncomplete, CheckpointUnavailable) as exc:
        response.status_code, code, message = _conversation_error(exc)
        return error_response(code, message).model_copy(update={"conversation_id": payload.conversation_id})
    if result.error and result.error.code in {
        "agent_not_configured", "model_unavailable", "model_authentication_failed",
        "model_rate_limited", "tool_unavailable",
    }:
        response.status_code = _UNAVAILABLE
    if payload.conversation_id is not None and result.conversation_id is None:
        return result.model_copy(update={"conversation_id": payload.conversation_id})
    return result


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(
    conversation_id: UUID, profile_id: UUID, db: DatabaseSession, request: Request
) -> ConversationHistory:
    try:
        _authorize(profile_id, db)
        with _store(request).conversation(profile_id, conversation_id) as thread:
            messages = display_messages(completed_messages(thread))
    except ConversationNotFound:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Conversation not found") from None
    except (ConversationBusy, ConversationIncomplete, CheckpointUnavailable) as exc:
        status_code, _, message = _conversation_error(exc)
        raise HTTPException(status_code, detail=message) from None
    except SQLAlchemyError:
        raise HTTPException(_UNAVAILABLE, detail="The profile database is unavailable.") from None
    return ConversationHistory(conversation_id=conversation_id, messages=messages)
