import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from uuid import UUID

from fastapi import HTTPException
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agent.checkpoint import ConversationCheckpoint, conversation_config
from app.core.config import get_settings
from app.models import Conversation, UserProfile

_LOGIN_PASSWORDS = {
    "rolelens_candidate": "ROLELENS_CANDIDATE_DB_PASSWORD",
    "rolelens_admin_runtime": "ROLELENS_ADMIN_DB_PASSWORD",
    "rolelens_checkpoint": "ROLELENS_CHECKPOINT_DB_PASSWORD",
}


@cache
def runtime_engine(login: str):
    password = os.environ.get(_LOGIN_PASSWORDS[login])
    if not password:
        raise HTTPException(503, "Workspace database unavailable")
    url = get_settings().database_url.set(username=login, password=password)
    return create_engine(
        url, pool_pre_ping=True, pool_size=2, max_overflow=0, pool_timeout=4, hide_parameters=True,
        connect_args={"connect_timeout": 5, "options": "-c statement_timeout=5000"},
    )


_SET_ACCOUNT = text("SELECT set_config('rolelens.account_id', :account_id, true)")
_ACTIVE_ROLE = text("SELECT rolelens_private.active_role(:role)")


@contextmanager
def owned_database(login: str, account_id: UUID) -> Iterator[Session]:
    """Keep identity and all owned operations in the same transaction."""
    try:
        with Session(runtime_engine(login)) as db, db.begin():
            db.execute(_SET_ACCOUNT, {"account_id": str(account_id)})
            if not db.scalar(_ACTIVE_ROLE, {"role": "admin" if login == "rolelens_admin_runtime" else "candidate"}):
                raise HTTPException(403, "Forbidden")
            yield db
    except SQLAlchemyError:
        raise HTTPException(503, "Workspace database unavailable") from None


@contextmanager
def owned_checkpoint(account_id: UUID, conversation_id: UUID) -> Iterator[ConversationCheckpoint]:
    """Open a checkpoint using an owned conversation and its server-selected profile."""
    with owned_database("rolelens_checkpoint", account_id) as db:
        profile_id = db.scalar(select(UserProfile.id).join(
            Conversation, Conversation.account_id == UserProfile.account_id,
        ).where(Conversation.id == conversation_id))
        if profile_id is None:
            raise HTTPException(404, "Conversation not found")
        config = conversation_config(profile_id, conversation_id)
        config["configurable"]["checkpoint_ns"] = ""
        thread = config["configurable"]["thread_id"]
        lock = db.scalar(text("SELECT pg_try_advisory_xact_lock(hashtextextended(:thread, 0))"), {"thread": thread})
        if not lock:
            raise HTTPException(409, "Conversation busy")
        db.execute(text("SET LOCAL search_path TO rolelens_v2_checkpoints, pg_catalog"))
        connection = db.connection().connection.driver_connection
        yield ConversationCheckpoint(conversation_id, config, PostgresSaver(connection))
