import json
from functools import partial
from unittest.mock import Mock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_openai import ChatOpenAI
from sqlalchemy import Connection
from sqlalchemy.orm import Session

from app.agent import service
from app.agent.config import AgentSettings, get_agent_settings
from app.agent.intent import authorizes_patch
from app.api import agent as agent_api
from app.schemas.profile import ProfilePatch
from app.search import semantic
from app.search.embeddings import EmbeddingError
from scripts import smoke_agent_live as smoke
from test_agent import VECTOR, add_job, create_profile, post


def test_no_live_flag_exits_before_reading_settings(monkeypatch, capsys) -> None:
    settings = Mock()
    monkeypatch.setattr(smoke, "get_agent_settings", settings)
    assert smoke.main([]) == 0
    settings.assert_not_called()
    assert "skipped" in capsys.readouterr().out


def test_live_flag_with_no_key_stops_before_opening_the_app(monkeypatch, capsys) -> None:
    settings = AgentSettings.model_construct(model="gpt-5.4-mini", demo_profile_id=uuid4())
    monkeypatch.setattr(smoke, "get_agent_settings", Mock(return_value=settings))
    run = Mock()
    monkeypatch.setattr(smoke, "run_checks", run)
    monkeypatch.setenv("ROLELENS_AGENT_MAX_TOOL_ROUNDS", "4")
    assert smoke.main(["--live"]) == 1
    run.assert_not_called()
    assert "ROLELENS_LLM_API_KEY" in capsys.readouterr().err


def test_missing_embedding_model_stops_before_chat(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    profile = create_profile(client, **smoke.DEMO_PROFILE)
    monkeypatch.setattr(semantic, "encode_search_query", Mock(side_effect=EmbeddingError("internal details")))
    chat = Mock()
    monkeypatch.setattr(smoke, "chat_turn", chat)
    with pytest.raises(smoke.SmokeFailure, match="The local embedding model is unavailable"):
        smoke.run_checks(UUID(profile["id"]))
    chat.assert_not_called()


@pytest.mark.parametrize("fields", [
    {"constraints": {"hard_constraints": {"work_modes": ["onsite"]}}},
    {"constraints": {"hard_constraints": {"employment_types": ["full-time"]}}},
    {"work_mode_preferences": ["remote"]},
    {"candidate_skills": ["Python"]},
])
def test_explicit_save_phrase_does_not_authorize_other_values_or_fields(fields: dict) -> None:
    assert not authorizes_patch(smoke.PROMPT_C, ProfilePatch.model_validate(fields))


@pytest.mark.parametrize(("status", "error"), [
    (401, "model_authentication_failed"),
    (403, "model_authentication_failed"),
    (429, "model_rate_limited"),
])
def test_openai_http_error_is_sanitized_and_never_retried(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    status: int, error: str,
) -> None:
    profile = create_profile(client)
    settings = AgentSettings.model_validate({
        "ROLELENS_AGENT_DEMO_PROFILE_ID": profile["id"],
        "ROLELENS_AGENT_MODEL": "gpt-5.4-mini",
        "ROLELENS_LLM_API_KEY": "offline-test-credential",
    })
    monkeypatch.setattr(agent_api, "get_agent_settings", lambda: settings)
    send = Mock(return_value=httpx.Response(status, json={"error": {"message": "provider-secret-sentinel"}}))
    with httpx.Client(transport=httpx.MockTransport(send)) as http_client:
        monkeypatch.setattr(service, "ChatOpenAI", partial(ChatOpenAI, http_client=http_client))
        response = post(client, profile, smoke.PROMPT_A)
    assert response.status_code == 503 and response.json()["error"]["code"] == error
    assert response.json()["tools_invoked"] == []
    assert "provider-secret-sentinel" not in response.text + caplog.text
    assert "offline-test-credential" not in response.text + caplog.text
    send.assert_called_once()


@pytest.mark.usefixtures("isolated_jobs")
@pytest.mark.parametrize("repeat_run", [False, True])
def test_live_smoke_scenarios_with_real_sdk_and_postgresql(
    client: TestClient, db_session: Session, db_connection: Connection,
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], repeat_run: bool,
) -> None:
    add_job(db_session)
    add_job(db_session, work_mode="onsite")
    add_job(db_session, employment_type="full-time")
    profile = create_profile(client, **smoke.DEMO_PROFILE)
    profile_path = f"/api/profiles/{profile['id']}"
    saved_hard_constraints = {"work_modes": ["remote"], "employment_types": ["internship"]}
    if repeat_run:
        response = client.patch(profile_path, json={"constraints": {"hard_constraints": saved_hard_constraints}})
        assert response.status_code == 200

    monkeypatch.setenv("ROLELENS_AGENT_DEMO_PROFILE_ID", profile["id"])
    monkeypatch.setenv("ROLELENS_AGENT_MODEL", "qwen/qwen3-32b")
    monkeypatch.setenv("ROLELENS_LLM_API_KEY", "offline-test-credential")
    monkeypatch.setenv("ROLELENS_LLM_BASE_URL", "https://api.groq.com/openai/v1")
    monkeypatch.setenv("ROLELENS_AGENT_MAX_TOOL_ROUNDS", "8")
    monkeypatch.setattr(smoke, "get_engine", lambda: db_connection)
    monkeypatch.setattr(semantic, "encode_search_query", Mock(return_value=VECTOR))
    calls = iter([
        ("get_profile", {}),
        ("search_jobs", {"query": "Python backend internships"}),
        ("update_preferences", {"constraints": {"hard_constraints": saved_hard_constraints}}),
        ("search_jobs", {"query": "Python backend internships"}),
    ])
    payloads = []

    def provider(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
        payload = json.loads(request.content)
        payloads.append(payload)
        name, args = next(calls)
        return httpx.Response(200, json={
            "id": f"chatcmpl-{len(payloads)}",
            "object": "chat.completion",
            "created": 0,
            "model": "openai/gpt-oss-120b",
            "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
                "role": "assistant", "content": None, "tool_calls": [{
                    "id": f"call-{len(payloads)}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }],
            }}],
        })

    try:
        with httpx.Client(transport=httpx.MockTransport(provider)) as http_client:
            monkeypatch.setattr(service, "ChatOpenAI", partial(ChatOpenAI, http_client=http_client))
            assert smoke.main(["--live"]) == 0
        assert get_agent_settings().max_tool_rounds == 1
    finally:
        get_agent_settings.cache_clear()
    assert len(payloads) == 4
    assert all(payload["model"] == "openai/gpt-oss-120b" and "temperature" not in payload
               and payload["reasoning_effort"] == "low" for payload in payloads)
    assert all({tool["function"]["name"] for tool in payload["tools"]} == {
        "get_profile", "search_jobs", "update_preferences", "explain_match"
    } for payload in payloads)
    thread = payloads[-1]["messages"]
    assert [message["content"] for message in thread if message["role"] == "user"] == [
        smoke.PROMPT_A, smoke.PROMPT_B, smoke.PROMPT_C, smoke.PROMPT_D,
    ]
    assert any("Your preference request was saved." in message["content"]
               for message in thread if message["role"] == "assistant")
    output = capsys.readouterr().out
    assert "offline-test-credential" not in output
    for scenario, tool in zip("ABCD", ("get_profile", "search_jobs", "update_preferences", "search_jobs"), strict=True):
        assert f"{scenario} tools invoked: {tool}" in output
        assert f"{scenario} passed." in output
    assert ("Cleared the demo" in output) == repeat_run
    assert len(client.get(f"{profile_path}/history").json()) == (3 if repeat_run else 1)
