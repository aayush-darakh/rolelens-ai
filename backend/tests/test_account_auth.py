from contextlib import contextmanager
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import text

from app.api import account_auth

PREFIX = "/api/auth/internal"
TOKEN = "a" * 64
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
GOOGLE = {"issuer": "https://accounts.google.com", "subject": "verified-fixture-subject"}


def test_account_auth_denies_missing_configuration_and_forged_headers(client, monkeypatch):
    monkeypatch.delenv("ROLELENS_AUTH_ENABLED", raising=False)
    engine = Mock()
    monkeypatch.setattr(account_auth, "_auth_engine", engine)
    assert client.post(f"{PREFIX}/register", json=GOOGLE, headers=HEADERS).status_code == 404
    monkeypatch.setenv("ROLELENS_AUTH_ENABLED", "1")
    monkeypatch.setenv("ROLELENS_AUTH_SERVICE_TOKEN", TOKEN)
    assert client.post(f"{PREFIX}/register", json=GOOGLE, headers={
        "x-role": "admin", "x-account-id": "anything", "x-rolelens-demo-token": TOKEN,
    }).status_code == 404
    engine.assert_not_called()


@pytest.fixture
def auth_client(client, db_connection, monkeypatch):
    monkeypatch.setenv("ROLELENS_AUTH_ENABLED", "1")
    monkeypatch.setenv("ROLELENS_AUTH_SERVICE_TOKEN", TOKEN)

    @contextmanager
    def transaction():
        with db_connection.begin_nested():
            yield db_connection

    monkeypatch.setattr(account_auth, "_auth_engine", lambda: Mock(begin=transaction, connect=transaction))
    return client


def post(client, action, data):
    return client.post(f"{PREFIX}/{action}", headers=HEADERS, json=data)


def test_account_auth_registers_once_and_revokes_sessions(auth_client):
    assert post(auth_client, "register", GOOGLE | {"role": "admin"}).status_code == 422
    assert post(auth_client, "register", GOOGLE | {"issuer": "https://other.example"}).status_code == 422
    first = post(auth_client, "register", GOOGLE)
    assert first.status_code == 200
    first = first.json()
    second = post(auth_client, "register", GOOGLE).json()
    assert UUID(first["account_id"]) == UUID(second["account_id"])
    assert first["role"] == second["role"] == "candidate"
    assert first["session_id"] != second["session_id"]
    session = {"session_id": first["session_id"]}
    assert post(auth_client, "session", session).json() == first
    assert post(auth_client, "revoke", session).status_code == 204
    assert post(auth_client, "session", session).status_code == 401
    assert post(auth_client, "session", {"session_id": second["session_id"]}).status_code == 200


def test_account_auth_rejects_disabled_accounts_and_expired_sessions(auth_client, db_connection):
    current = post(auth_client, "register", GOOGLE).json()
    session = {"session_id": current["session_id"]}
    db_connection.execute(text("UPDATE auth_sessions SET expires_at = now() WHERE id = :id"),
                          {"id": UUID(current["session_id"])})
    assert post(auth_client, "session", session).status_code == 401
    current = post(auth_client, "register", GOOGLE).json()
    db_connection.execute(text("UPDATE user_accounts SET status = 'disabled' WHERE id = :id"),
                          {"id": UUID(current["account_id"])})
    assert post(auth_client, "session", {"session_id": current["session_id"]}).status_code == 401
    assert post(auth_client, "register", GOOGLE).status_code == 403


def test_personal_details_validate_and_persist_across_sessions(auth_client, db_connection):
    current = post(auth_client, "register", GOOGLE).json()
    session = {"session_id": current["session_id"]}
    read = "account/details"
    write = "account/details/update"
    existing = post(auth_client, read, session).json()
    assert existing["registered_at"]
    assert {key: existing[key] for key in ("has_details", "first_name", "surname", "birthdate")} == {
        "has_details": False, "first_name": None, "surname": None, "birthdate": None,
    }
    details = {"first_name": "  Zoë 李  ", "surname": None, "birthdate": "2000-02-29"}
    for invalid in (
        {"role": "admin"}, {"status": "active"}, {"email": "private@example.test"},
        {"google_subject": "another-account"}, {"first_name": "é" * 81},
        {"surname": "line\nbreak"}, {"birthdate": "2001-02-29"}, {"birthdate": "2999-01-01"},
        {"birthdate": 0}, {"birthdate": "01/02/2000"},
    ):
        assert post(auth_client, write, session | {"details": details | invalid}).status_code == 422
    assert post(auth_client, write, session | {"details": details}).status_code == 204
    renewed = post(auth_client, "register", GOOGLE).json()
    next_session = {"session_id": renewed["session_id"]}
    assert post(auth_client, read, next_session).json() == (
        existing | details | {"first_name": "Zoë 李", "has_details": True}
    )
    assert post(auth_client, write, next_session | {"details": dict.fromkeys(details)}).status_code == 204
    assert post(auth_client, read, session).json() == existing | {"has_details": True}
    assert post(auth_client, "revoke", session).status_code == 204
    assert post(auth_client, read, session).status_code == 401
    assert post(auth_client, write, session | {"details": details}).status_code == 401
    db_connection.execute(text("UPDATE user_accounts SET status = 'disabled' WHERE id = :id"),
                          {"id": UUID(current["account_id"])})
    assert post(auth_client, read, next_session).status_code == 401
    assert post(auth_client, write, next_session | {"details": details}).status_code == 401
