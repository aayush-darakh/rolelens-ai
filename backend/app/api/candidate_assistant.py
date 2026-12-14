from contextlib import contextmanager
from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from pydantic_settings import SettingsError
from sqlalchemy import func, select, tuple_

from app.agent import service
from app.agent.config import GROQ_BASE_URL, GROQ_MODEL, get_agent_settings
from app.agent.history import ConversationIncomplete, ConversationNotFound, completed_messages, display_messages
from app.agent.limits import admit_turn
from app.agent.tools import ToolContext
from app.api.account_auth import CANDIDATE_PREFIX, require_service
from app.api.authorization import Candidate, CandidateDatabase
from app.api.candidate import validate_envelope, validate_url
from app.db.ownership import OwnedCheckpoint, owned_checkpoint
from app.models import Conversation
from app.schemas.agent import AgentChatResponse, ConversationMessage

router = APIRouter(prefix=f"{CANDIDATE_PREFIX}/assistant", include_in_schema=False,
                   dependencies=[Depends(require_service), Depends(validate_url), Depends(validate_envelope)])

_PAGE = 20
_MAX_TURNS = 40
_PROVIDER_ERROR = "AI Conversation Mode is unavailable. Try Guided Mode."


class ListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    before: UUID | None = None


class ChatInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]+$")]


class ConversationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: UUID


class RenameInput(ConversationInput):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00]+$")]


class HistoryInput(ConversationInput):
    offset: int = Field(default=0, ge=0, le=2 * _MAX_TURNS, strict=True)


class ConversationItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    updated_at: datetime


class ConversationPage(BaseModel):
    conversations: list[ConversationItem]
    next_cursor: UUID | None


class MessagePage(BaseModel):
    messages: list[ConversationMessage]
    next_offset: int | None


def read_thread(thread: OwnedCheckpoint):
    try:
        return completed_messages(thread)
    except ConversationNotFound:
        return []
    except ConversationIncomplete:
        raise HTTPException(409, "Conversation could not be read. Start a new conversation.") from None


@router.post("/list")
def list_conversations(data: ListInput, account: Candidate, db: CandidateDatabase) -> ConversationPage:
    query = select(Conversation).where(Conversation.account_id == account.account_id)
    if data.before is not None:
        cursor = db.get(Conversation, data.before)
        if cursor is None:
            raise HTTPException(404, "Conversation not found")
        query = query.where(tuple_(Conversation.created_at, Conversation.id) < (cursor.created_at, cursor.id))
    rows = db.scalars(query.order_by(Conversation.created_at.desc(), Conversation.id.desc()).limit(_PAGE + 1)).all()
    return ConversationPage(
        conversations=[ConversationItem.model_validate(row) for row in rows[:_PAGE]],
        next_cursor=rows[_PAGE - 1].id if len(rows) > _PAGE else None,
    )


@router.post("/history")
def history(data: HistoryInput, account: Candidate) -> MessagePage:
    with owned_checkpoint(account.account_id, data.conversation_id) as thread:
        messages = display_messages(read_thread(thread))
    end = max(0, len(messages) - data.offset)
    start = max(0, end - _PAGE)
    return MessagePage(messages=messages[start:end], next_offset=data.offset + _PAGE if start else None)


@router.post("/rename")
def rename(data: RenameInput, account: Candidate) -> ConversationItem:
    with owned_checkpoint(account.account_id, data.conversation_id) as thread:
        row = thread.db.get(Conversation, data.conversation_id)
        row.title = data.title
        thread.db.flush()
        return ConversationItem.model_validate(row)


@router.post("/delete", status_code=204)
def delete(data: ConversationInput, account: Candidate) -> None:
    with owned_checkpoint(account.account_id, data.conversation_id) as thread:
        thread.saver.delete_thread(thread.config["configurable"]["thread_id"])
        thread.db.delete(thread.db.get(Conversation, data.conversation_id))


@router.post("/chat", response_model_exclude={"profile"})
def chat(data: ChatInput, account: Candidate) -> AgentChatResponse:
    try:
        settings = get_agent_settings()
    except (SettingsError, ValidationError):
        raise HTTPException(503, _PROVIDER_ERROR) from None
    if settings.endpoint != GROQ_BASE_URL or settings.selected_model not in {GROQ_MODEL, "openai/gpt-oss-20b"}:
        raise HTTPException(503, _PROVIDER_ERROR)

    conversation_id = data.conversation_id or uuid4()
    with owned_checkpoint(account.account_id, conversation_id, create=data.conversation_id is None) as thread:
        messages = read_thread(thread)
        if len(display_messages(messages)) >= 2 * _MAX_TURNS:
            raise HTTPException(409, "This conversation reached its message limit. Start a new conversation.")

        @contextmanager
        def tool_session():
            with thread.db.begin_nested():
                yield thread.db

        try:
            with admit_turn(account.account_id):
                result = service.run_agent(
                    ToolContext(thread.profile_id, data.message, tool_session, account_id=account.account_id),
                    settings, thread, messages,
                )
        except ConversationIncomplete:
            raise HTTPException(503, _PROVIDER_ERROR) from None
        if result.error and result.error.code == "model_rate_limited":
            raise HTTPException(429, _PROVIDER_ERROR)
        if result.error and result.error.code in {"model_unavailable", "model_authentication_failed", "agent_not_configured", "tool_unavailable"}:
            raise HTTPException(503, _PROVIDER_ERROR)
        thread.db.get(Conversation, conversation_id).updated_at = thread.db.scalar(select(func.clock_timestamp()))
        return result
