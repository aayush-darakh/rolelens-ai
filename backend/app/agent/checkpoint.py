import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import blake2b
from threading import Lock
from uuid import UUID

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection, Error, sql
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import ValidationError
from pydantic_settings import SettingsError

from app.core.config import get_settings

CHECKPOINT_SCHEMA = "rolelens_agent"


class CheckpointUnavailable(RuntimeError):
    """The checkpoint store cannot currently be reached."""


class ConversationBusy(RuntimeError):
    """Another request is using this conversation."""


@dataclass(frozen=True)
class ConversationCheckpoint:
    conversation_id: UUID
    config: RunnableConfig
    saver: PostgresSaver


def conversation_config(profile_id: UUID, conversation_id: UUID) -> RunnableConfig:
    return {"configurable": {"thread_id": f"rolelens:{profile_id}:{conversation_id}"}}


@contextmanager
def _advisory_lock(connection: Connection, scope: str) -> Iterator[None]:
    key = int.from_bytes(blake2b(scope.encode(), digest_size=8).digest(), "big", signed=True)
    result = connection.execute(
        "SELECT pg_try_advisory_lock(%s::bigint) AS locked", (key,)
    ).fetchone()
    if not result["locked"]:
        raise ConversationBusy
    try:
        yield
    finally:
        try:
            connection.execute("SELECT pg_advisory_unlock(%s::bigint)", (key,))
        except Error:
            # A connection that may still hold a session lock must not return to the pool.
            connection.close()
            raise


class CheckpointStore:
    def __init__(self, schema: str = CHECKPOINT_SCHEMA) -> None:
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", schema):
            raise ValueError("Invalid internal checkpoint schema name")
        self.schema = schema
        self._pool: ConnectionPool | None = None
        self._lifecycle_lock = Lock()

    def start(self) -> ConnectionPool:
        with self._lifecycle_lock:
            if self._pool is not None:
                return self._pool
            pool = None
            try:
                settings = get_settings()
                kwargs = settings.database_url.translate_connect_args(username="user", database="dbname")
                kwargs.update(
                    autocommit=True,
                    row_factory=dict_row,
                    prepare_threshold=0,
                    connect_timeout=5,
                    options=f"-c search_path={self.schema}",
                )
                pool = ConnectionPool(
                    kwargs=kwargs,
                    min_size=1,
                    max_size=5,
                    timeout=5,
                    check=ConnectionPool.check_connection,
                    open=False,
                    name="rolelens-checkpoints",
                )
                pool.open(wait=True, timeout=5)
                with pool.connection() as connection:
                    with _advisory_lock(connection, f"{self.schema}:setup"):
                        connection.execute(
                            sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema))
                        )
                        PostgresSaver(connection).setup()
            except (Error, ValidationError, SettingsError, ConversationBusy):
                if pool is not None:
                    pool.close()
                raise CheckpointUnavailable from None
            self._pool = pool
            return pool

    @contextmanager
    def conversation(
        self, profile_id: UUID, conversation_id: UUID
    ) -> Iterator[ConversationCheckpoint]:
        config = conversation_config(profile_id, conversation_id)
        key = config["configurable"]["thread_id"]
        try:
            with self.start().connection() as connection:
                with _advisory_lock(connection, f"{self.schema}:{key}"):
                    yield ConversationCheckpoint(conversation_id, config, PostgresSaver(connection))
        except Error:
            raise CheckpointUnavailable from None

    def close(self) -> None:
        with self._lifecycle_lock:
            if self._pool is not None:
                self._pool.close()
                self._pool = None
