from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import SystemMessage, ToolMessage
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import OperationalError
from sqlalchemy.orm import Session

from app import main
from app.agent import graph as agent_graph
from app.agent.checkpoint import CheckpointStore, CheckpointUnavailable
from app.api import agent as agent_api
from app.db.session import get_db
from app.search import semantic
from test_agent import PATH, VECTOR, add_job, call, configure, create_profile, use_model


def chat(client: TestClient, profile: dict, message: str, conversation_id: str | None = None):
    body = {"profile_id": profile["id"], "message": message}
    if conversation_id is not None:
        body["conversation_id"] = conversation_id
    return client.post(PATH, json=body)


def history(client: TestClient, profile: dict, conversation_id: str):
    return client.get(
        f"/api/agent/conversations/{conversation_id}/messages",
        params={"profile_id": profile["id"]},
    )


def test_official_setup_is_idempotent_and_pools_close(checkpoint_schema: str) -> None:
    expected_tables = {"checkpoint_migrations", "checkpoints", "checkpoint_blobs", "checkpoint_writes"}
    versions = []
    for _ in range(2):
        store = CheckpointStore(checkpoint_schema)
        pool = store.start()
        try:
            assert store.start() is pool and not pool.closed
            with pool.connection() as connection:
                tables = connection.execute(
                    "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
                ).fetchall()
                assert {row["tablename"] for row in tables} == expected_tables
                versions.append(connection.execute(
                    "SELECT count(*) AS migrations FROM checkpoint_migrations"
                ).fetchone()["migrations"])
        finally:
            store.close()
        assert pool.closed
    assert versions[0] == versions[1] > 0


@pytest.mark.usefixtures("isolated_jobs")
def test_a_followup_restores_search_context_and_explains_the_saved_job(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = add_job(db_session)
    profile = create_profile(client, candidate_skills=["FastAPI"])
    configure(monkeypatch, profile["id"])
    monkeypatch.setattr(semantic, "encode_search_query", Mock(return_value=VECTOR))
    planner = use_model(
        monkeypatch,
        call("search_jobs", {"query": "Python backend internships"}),
        call("explain_match", {"job_id": str(job_id)}),
    )

    first_message = "Find Python backend internships."
    first = chat(client, profile, first_message).json()
    conversation_id = first["conversation_id"]
    assert UUID(conversation_id).version == 4
    assert first["tools_invoked"] == ["search_jobs"]
    assert first["recommendations"][0]["job_id"] == str(job_id)

    second_message = "Which of those opportunities matches my FastAPI experience?"
    response = chat(client, profile, second_message, conversation_id)
    assert response.status_code == 200
    second = response.json()
    assert second["conversation_id"] == conversation_id
    assert second["tools_invoked"] == ["explain_match"] and second["recommendations"] == []
    assert second["match_explanation"]["job_id"] == str(job_id)
    assert second["match_explanation"]["explanation"]["matched_required_skills"] == ["fastapi"]

    context = planner.invoke.call_args_list[1].args[0]
    assert [message.type for message in context] == ["system", "human", "ai", "human"]
    assert context[1].content == first_message and context[3].content == second_message
    assert first["assistant_response"] in context[2].content and str(job_id) in context[2].content
    saved = history(client, profile, conversation_id)
    assert saved.status_code == 200
    assert saved.json() == {"conversation_id": conversation_id, "messages": [
        {"role": "user", "content": first_message},
        {"role": "assistant", "content": first["assistant_response"]},
        {"role": "user", "content": second_message},
        {"role": "assistant", "content": second["assistant_response"]},
    ]}


def test_b_fresh_fastapi_lifespan_restores_checkpoint_and_closes_previous_pool(
    db_connection, checkpoint_schema: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main, "CheckpointStore", lambda: CheckpointStore(checkpoint_schema))

    def override_db():
        with Session(db_connection, join_transaction_mode="create_savepoint") as db:
            yield db

    main.app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(main.app) as first_client:
            profile = create_profile(first_client, candidate_skills=["Python"])
            configure(monkeypatch, profile["id"])
            use_model(monkeypatch, call("get_profile"))
            first = chat(first_client, profile, "Show my saved technical skills.").json()
            conversation_id = first["conversation_id"]
            old_store = main.app.state.checkpoint_store
            old_pool = old_store.start()
        assert old_pool.closed

        with TestClient(main.app) as next_client:
            new_store = main.app.state.checkpoint_store
            new_pool = new_store.start()
            assert new_store is not old_store and new_pool is not old_pool
            planner = use_model(monkeypatch, call("get_profile"))
            response = chat(next_client, profile, "Can you show them again?", conversation_id)
            assert response.status_code == 200 and response.json()["conversation_id"] == conversation_id
            messages = planner.invoke.call_args.args[0]
            assert messages[1].content == "Show my saved technical skills."
            assert messages[2].content == first["assistant_response"]
        assert new_pool.closed
    finally:
        del main.app.dependency_overrides[get_db]


def test_c_conversations_for_one_profile_keep_separate_histories(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    configure(monkeypatch, profile["id"])
    planner = use_model(monkeypatch, call("get_profile"), call("get_profile"), call("get_profile"))
    a = chat(client, profile, "First conversation, show my preferences.").json()["conversation_id"]
    b = chat(client, profile, "Second conversation, show my preferences.").json()["conversation_id"]
    assert a != b
    assert chat(client, profile, "Continue the first conversation.", a).status_code == 200
    messages = planner.invoke.call_args.args[0]
    assert "First conversation" in messages[1].content
    assert all("Second conversation" not in message.content for message in messages)
    assert len(history(client, profile, b).json()["messages"]) == 2
    assert len(history(client, profile, a).json()["messages"]) == 4


@pytest.mark.usefixtures("isolated_jobs")
def test_d_and_f_preferences_survive_new_conversations_without_replaying_updates(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    remote = add_job(db_session)
    add_job(db_session, work_mode="onsite")
    profile = create_profile(client, candidate_skills=["Python"])
    configure(monkeypatch, profile["id"])
    monkeypatch.setattr(semantic, "encode_search_query", Mock(return_value=VECTOR))
    patch = {"constraints": {"hard_constraints": {"work_modes": ["remote"]}}}
    planner = use_model(
        monkeypatch,
        call("update_preferences", patch),
        call("search_jobs", {"query": "Python"}),
        call("get_profile"),
        call("update_preferences", patch),
    )
    updated = chat(client, profile, "Change my work preference to remote only.").json()
    assert updated["tools_invoked"] == ["update_preferences"]
    update_id = updated["conversation_id"]
    result = chat(client, profile, "Find Python jobs.").json()
    assert result["conversation_id"] != update_id
    assert result["tools_invoked"] == ["search_jobs"]
    assert [job["job_id"] for job in result["recommendations"]] == [str(remote)]
    assert [message.type for message in planner.invoke.call_args_list[1].args[0]] == ["system", "human"]

    resumed = chat(client, profile, "Show my preferences.", update_id).json()
    assert resumed["tools_invoked"] == ["get_profile"]
    assert resumed["profile"]["constraints"]["hard_constraints"]["work_modes"] == ["remote"]
    denied = chat(client, profile, "Show my preferences again.", update_id).json()
    assert denied["error"]["code"] == "clarification_required"
    assert len(client.get(f"/api/profiles/{profile['id']}/history").json()) == 1


def test_e_other_authorized_profile_cannot_resume_or_read_a_thread(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    other = create_profile(client)
    configure(monkeypatch, profile["id"])
    planner = use_model(monkeypatch, call("get_profile"))
    created = chat(client, profile, "Show my profile.").json()
    conversation_id = created["conversation_id"]
    assert chat(client, other, "Show the prior reply.", conversation_id).status_code == 404
    configure(monkeypatch, other["id"])
    response = chat(client, other, "Show the prior reply.", conversation_id)
    assert response.status_code == 404 and response.json() == {"detail": "Conversation not found"}
    assert history(client, other, conversation_id).status_code == 404
    assert history(client, other, str(uuid4())).status_code == 404
    assert planner.invoke.call_count == 1


def test_g_missing_model_configuration_preserves_existing_history(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    configure(monkeypatch, profile["id"])
    settings = agent_api.get_agent_settings().model_copy(update={"api_key": None, "model": "test-model"})
    monkeypatch.setattr(agent_api, "get_agent_settings", lambda: settings)
    with monkeypatch.context() as mocked:
        use_model(mocked, call("get_profile"))
        first = chat(client, profile, "Show my saved preferences.").json()
    conversation_id = first["conversation_id"]
    before = history(client, profile, conversation_id).json()

    response = chat(client, profile, "Find Python jobs.", conversation_id)
    assert response.status_code == 503 and response.json()["error"]["code"] == "agent_not_configured"
    assert response.json()["conversation_id"] == conversation_id
    assert history(client, profile, conversation_id).json() == before
    new = chat(client, profile, "Start another conversation.")
    assert new.status_code == 503 and new.json()["conversation_id"] is None


def test_history_excludes_private_payloads_system_prompt_and_internal_writes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    sentinel = "private-tool-result-sentinel"
    profile = create_profile(client, constraints={"private_context": sentinel})
    configure(monkeypatch, profile["id"])
    use_model(monkeypatch, call("get_profile"))
    reply = chat(client, profile, "Show preferences.").json()
    conversation_id = reply["conversation_id"]
    assert reply["profile"]["constraints"]["private_context"] == sentinel
    response = history(client, profile, conversation_id)
    assert response.status_code == 200
    assert sentinel not in response.text and "Tool completed" not in response.text
    assert "You are RoleLens" not in response.text
    assert [set(message) for message in response.json()["messages"]] == [
        {"role", "content"}, {"role", "content"},
    ]

    store = main.app.state.checkpoint_store
    with store.conversation(UUID(profile["id"]), UUID(conversation_id)) as thread:
        snapshots = list(thread.saver.list(thread.config))
    assert snapshots and all(sentinel not in repr(snapshot) for snapshot in snapshots)
    persisted = snapshots[0].checkpoint["channel_values"]["messages"]
    assert any(isinstance(message, ToolMessage) for message in persisted)
    assert persisted[-1].content == reply["assistant_response"]


def test_incomplete_turn_is_not_replayed_after_a_committed_tool_write(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    configure(monkeypatch, profile["id"])
    use_model(monkeypatch, call("get_profile"))
    conversation_id = chat(client, profile, "Show preferences.").json()["conversation_id"]
    planner = use_model(monkeypatch, call("update_preferences", {
        "constraints": {"hard_constraints": {"work_modes": ["remote"]}}
    }))
    with monkeypatch.context() as fail:
        fail.setattr(agent_graph, "render_reply", Mock(side_effect=RuntimeError("internal error")))
        response = chat(client, profile, "Change my work preference to remote only.", conversation_id)
    assert response.status_code == 409 and response.json()["error"]["code"] == "conversation_incomplete"
    assert history(client, profile, conversation_id).status_code == 409
    assert chat(client, profile, "Show preferences.", conversation_id).status_code == 409
    assert planner.invoke.call_count == 1
    url = f"/api/profiles/{profile['id']}"
    assert client.get(url).json()["constraints"]["hard_constraints"]["work_modes"] == ["remote"]
    assert len(client.get(url + "/history").json()) == 1


def test_chat_reports_busy_conversation_without_parallel_execution(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    configure(monkeypatch, profile["id"])
    planner = use_model(monkeypatch, call("get_profile"))
    conversation_id = chat(client, profile, "Show preferences.").json()["conversation_id"]
    with main.app.state.checkpoint_store.conversation(UUID(profile["id"]), UUID(conversation_id)):
        busy = chat(client, profile, "Continue.", conversation_id)
    assert busy.status_code == 409 and busy.json()["error"]["code"] == "conversation_busy"
    assert planner.invoke.call_count == 1


def test_malformed_checkpoint_is_rejected_without_exposing_its_contents(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    configure(monkeypatch, profile["id"])
    planner = use_model(monkeypatch, call("get_profile"))
    conversation_id = chat(client, profile, "Show preferences.").json()["conversation_id"]
    monkeypatch.setattr(PostgresSaver, "get", Mock(return_value={"channel_values": {
        "turn_complete": True,
        "messages": [SystemMessage(content="private malformed checkpoint")],
    }}))
    response = chat(client, profile, "Continue.", conversation_id)
    assert response.status_code == 409 and response.json()["error"]["code"] == "conversation_incomplete"
    transcript = history(client, profile, conversation_id)
    assert transcript.status_code == 409
    assert "private malformed checkpoint" not in response.text + transcript.text
    assert planner.invoke.call_count == 1


def test_postgres_connection_errors_are_safe(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = create_profile(client)
    configure(monkeypatch, profile["id"])
    pool = main.app.state.checkpoint_store.start()
    monkeypatch.setattr(pool, "connection", Mock(side_effect=OperationalError("secret connection string")))
    response = chat(client, profile, "Find Python jobs.")
    assert response.status_code == 503 and response.json()["error"]["code"] == "checkpoint_unavailable"
    assert "secret connection string" not in response.text
    assert history(client, profile, str(uuid4())).status_code == 503
    assert client.get("/api/health").status_code == 200


def test_checkpoint_startup_failure_preserves_app_lifespan(monkeypatch: pytest.MonkeyPatch) -> None:
    store = Mock(spec=CheckpointStore)
    store.start.side_effect = CheckpointUnavailable
    monkeypatch.setattr(main, "CheckpointStore", lambda: store)
    with TestClient(main.app) as client:
        assert client.get("/api/health").status_code == 200
        store.start.assert_called_once()
    store.close.assert_called_once()


def test_conversation_identifiers_are_validated(client: TestClient) -> None:
    body = {"profile_id": str(uuid4()), "message": "Find jobs."}
    assert client.post(PATH, json=body | {"conversation_id": "bad-uuid"}).status_code == 422
    assert client.post(PATH, json=body | {"thread_id": "untrusted-thread"}).status_code == 422
    assert client.get("/api/agent/conversations/bad-uuid/messages", params={
        "profile_id": body["profile_id"]
    }).status_code == 422
