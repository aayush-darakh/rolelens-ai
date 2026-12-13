from collections import deque
from time import monotonic
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.agent.config import AgentSettings
from app.agent.tools import ToolContext, build_tools
from app.api import public_demo
from app.main import create_app

TOKEN = "test-token-" + "a" * 32
HEADERS = {"x-rolelens-demo-token": TOKEN}


@pytest.fixture
def public_client(monkeypatch):
    monkeypatch.setenv("ROLELENS_DEMO_SERVICE_TOKEN", TOKEN)
    monkeypatch.setattr(public_demo, "check_database", Mock())
    with TestClient(create_app(public=True)) as client:
        yield client


def test_public_service_requires_its_server_credential(public_client):
    assert public_client.get("/api/health").status_code == 200
    assert public_client.get("/api/health/db").status_code == 404
    assert public_client.get("/api/evaluation/report", headers={"x-rolelens-demo-token": "wrong"}).status_code == 404
    assert public_client.get("/api/evaluation/report", headers=HEADERS).status_code == 200


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/docs"), ("GET", "/openapi.json"), ("POST", "/api/agent/chat"),
    ("GET", "/api/agent/conversations/example/messages"), ("POST", "/api/profiles"),
    ("PATCH", "/api/profiles/example"), ("GET", "/api/profiles/example/history"),
    ("POST", "/api/jobs/search/personalized"),
])
def test_public_router_excludes_local_operations(public_client, method, path):
    kwargs = {"json": {}} if method == "POST" else {}
    assert public_client.request(method, path, headers=HEADERS, **kwargs).status_code == 404


def test_public_chat_rejects_identity_and_cannot_write(public_client):
    assert public_client.post("/api/demo/chat", json={"message": "Show my profile", "profile_id": str(uuid4())}, headers=HEADERS).status_code == 422
    assert public_client.post("/api/demo/chat", json={"message": "Show my profile", "conversation_id": str(uuid4())}, headers=HEADERS).status_code == 422
    assert public_client.patch("/api/demo/profile", headers=HEADERS, json={}).status_code == 405
    assert set(build_tools(ToolContext(uuid4(), "Update my preferred roles", Mock(), read_only=True))) == {
        "search_jobs", "get_profile", "explain_match",
    }


def test_public_chat_rate_limit_checks_before_provider(public_client, monkeypatch):
    provider = Mock()
    monkeypatch.setattr(public_demo, "get_chat_model", provider)
    monkeypatch.setattr(public_demo, "_model_requests", deque([monotonic()] * 6))
    result = public_client.post("/api/demo/chat", headers=HEADERS, json={"message": "Find AI jobs"})
    assert result.status_code == 429
    provider.assert_not_called()


def test_public_startup_rejects_local_owner(monkeypatch):
    monkeypatch.setenv("ROLELENS_DEMO_SERVICE_TOKEN", TOKEN)
    monkeypatch.setattr(public_demo, "get_agent_settings", lambda: AgentSettings.model_construct(demo_profile_id=uuid4()))
    monkeypatch.setattr(public_demo, "get_settings", lambda: Mock(postgres_db="rolelens", postgres_user="rolelens"))
    engine = Mock()
    monkeypatch.setattr(public_demo, "get_engine", engine)
    with pytest.raises(RuntimeError, match="dedicated database"):
        public_demo.check_database()
    engine.assert_not_called()
