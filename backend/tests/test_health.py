from collections.abc import Iterator
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic_settings import SettingsError
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import Session

from app.db import session
from app.main import app


@pytest.fixture
def db_session() -> Iterator[Mock]:
    db = Mock(spec=Session)
    app.dependency_overrides[session.get_db] = lambda: db
    try:
        yield db
    finally:
        del app.dependency_overrides[session.get_db]


def test_database_and_vector_are_healthy(db_session: Mock) -> None:
    db_session.scalar.return_value = True

    response = TestClient(app).get("/api/health/db")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "database": "reachable",
        "pgvector": "enabled",
    }
    assert str(db_session.execute.call_args.args[0]) == "SELECT 1"
    assert "pg_catalog.pg_extension" in str(db_session.scalar.call_args.args[0])


def test_missing_vector_extension_returns_service_unavailable(db_session: Mock) -> None:
    db_session.scalar.return_value = False

    response = TestClient(app).get("/api/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "pgvector extension unavailable"}


def test_database_connection_failure_hides_internal_details(db_session: Mock) -> None:
    db_session.execute.side_effect = OperationalError(
        "SELECT 1", None, OSError("internal database connection details")
    )

    response = TestClient(app).get("/api/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


@pytest.mark.parametrize("error_type", [OperationalError, InterfaceError])
@pytest.mark.parametrize("method,path,options", [
    ("GET", "/api/jobs", {}),
    ("GET", "/api/profiles/11111111-1111-4111-8111-111111111111", {}),
    ("GET", "/api/profiles/11111111-1111-4111-8111-111111111111/history", {}),
    ("PATCH", "/api/profiles/11111111-1111-4111-8111-111111111111", {"json": {"candidate_skills": ["Python"]}}),
])
def test_database_routes_return_safe_errors_during_disconnect(db_session, error_type, method, path, options):
    error = error_type("private query", None, OSError("private database connection details"))
    db_session.execute.side_effect = error
    db_session.scalar.side_effect = error
    db_session.get.side_effect = error
    db_session.begin.side_effect = error

    response = TestClient(app).request(method, path, **options)

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}


def test_invalid_database_settings_do_not_break_existing_health(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        session, "get_engine", Mock(side_effect=SettingsError("internal credential details"))
    )
    client = TestClient(app)

    response = client.get("/api/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
    assert client.get("/api/health").json() == {
        "status": "healthy",
        "service": "rolelens-backend",
    }
