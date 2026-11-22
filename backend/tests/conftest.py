from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, text
from sqlalchemy.orm import Session
from sqlalchemy.schema import DropSchema

from app import main
from app.agent.checkpoint import CheckpointStore
from app.db.session import get_db, get_engine
from app.main import app


@pytest.fixture
def db_connection() -> Iterator[Connection]:
    with get_engine().connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.fixture
def db_session(db_connection: Connection) -> Iterator[Session]:
    with Session(db_connection, join_transaction_mode="create_savepoint") as session:
        yield session


@pytest.fixture
def isolated_jobs(db_connection: Connection) -> None:
    db_connection.execute(
        text("CREATE TEMP TABLE jobs (LIKE public.jobs INCLUDING ALL) ON COMMIT DROP")
    )
    db_connection.execute(text("SET LOCAL search_path TO pg_temp, public"))


@pytest.fixture
def client(
    db_connection: Connection, checkpoint_schema: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.setattr(main, "CheckpointStore", lambda: CheckpointStore(checkpoint_schema))

    def override_db() -> Iterator[Session]:
        with Session(db_connection, join_transaction_mode="create_savepoint") as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        del app.dependency_overrides[get_db]


@pytest.fixture(scope="session")
def checkpoint_schema() -> Iterator[str]:
    schema = f"rolelens_test_{uuid4().hex}"
    try:
        yield schema
    finally:
        with get_engine().begin() as connection:
            connection.execute(DropSchema(schema, cascade=True, if_exists=True))
