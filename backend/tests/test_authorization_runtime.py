"""Run with ROLELENS_TEST_RBAC=1 against the disposable rolelens-v2-rbac-qa service."""

import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from collections import deque
from dataclasses import dataclass
from itertools import count
from pathlib import Path
from uuid import UUID, uuid4
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.base import empty_checkpoint
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from sqlalchemy import create_engine, delete, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.agent import limits, service
from app.agent.config import AgentSettings
from app.api import account_auth, public_demo
from app.core.config import EMBEDDING_DIMENSION
from app.core.config import get_settings
from app.db.ownership import owned_checkpoint, runtime_engine
from app.db.session import get_db, get_engine
from app.main import create_app
from app.models import Conversation, Job, SavedJob
from app.schemas.job import SYNTHETIC_SOURCE
from app.search import semantic
from app.search.embeddings import encode_job_documents

pytestmark = pytest.mark.skipif(os.environ.get("ROLELENS_TEST_RBAC") != "1", reason="requires disposable RBAC database")

ROLES = {
    "rolelens_account_auth": "ROLELENS_AUTH_DB_PASSWORD",
    "rolelens_candidate": "ROLELENS_CANDIDATE_DB_PASSWORD",
    "rolelens_admin_runtime": "ROLELENS_ADMIN_DB_PASSWORD",
    "rolelens_checkpoint": "ROLELENS_CHECKPOINT_DB_PASSWORD",
    "rolelens_admin_operator": "ROLELENS_ADMIN_OPERATOR_DB_PASSWORD",
}


def configure_account(connection, account):
    connection.execute(text("SELECT set_config('rolelens.account_id', :id, true)"), {"id": str(account)})


@pytest.fixture(scope="module")
def workspace():
    settings = get_settings()
    assert settings.postgres_host == "rolelens-v2-rbac-qa" and settings.postgres_db == "rolelens_demo"
    owner = get_engine()
    accounts = {label: uuid4() for label in ("a", "b", "admin", "disabled")}
    subjects = {label: f"fixture-{account}" for label, account in accounts.items()}
    profiles = {label: uuid4() for label in ("a", "b", "guest")}
    conversations = {label: uuid4() for label in ("a", "b")}
    sessions = {label: uuid4() for label in ("a", "b", "admin", "disabled", "expired", "bootstrap")}
    with pytest.MonkeyPatch.context() as patch:
        def credential(cursor, role, variable):
            password = secrets.token_hex(24)
            cursor.execute(sql.SQL("ALTER ROLE {} PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
            patch.setenv(variable, password)
            return password

        with owner.begin() as db:
            with db.connection.driver_connection.cursor() as cursor:
                if not db.scalar(text("SELECT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_demo_reader')")):
                    cursor.execute("CREATE ROLE rolelens_demo_reader LOGIN NOINHERIT")
                else:
                    cursor.execute("DROP POLICY IF EXISTS demo_jobs ON public.jobs")
                    cursor.execute("DROP POLICY IF EXISTS demo_profile ON public.user_profiles")
                guest_password = credential(cursor, "rolelens_demo_reader", "TEST_GUEST_DB_PASSWORD")
                for role, variable in ROLES.items():
                    credential(cursor, role, variable)
                cursor.execute(Path("scripts/public_reader.sql").read_text())
                cursor.execute(sql.SQL("CREATE POLICY demo_profile ON public.user_profiles FOR SELECT TO rolelens_demo_reader "
                                       "USING (id = {}::uuid)").format(sql.Literal(str(profiles["guest"]))))
            job = db.scalar(text("SELECT id FROM jobs LIMIT 1"))
            assert job
            for label, account in accounts.items():
                db.execute(text("INSERT INTO user_accounts(id,google_subject,status) VALUES (:id,:subject,:status)"),
                           {"id": account, "subject": subjects[label],
                            "status": "disabled" if label == "disabled" else "active"})
            for label, profile in profiles.items():
                db.execute(text("INSERT INTO user_profiles(id,account_id,preferred_roles) VALUES "
                                "(:id,:account,jsonb_build_array(CAST(:label AS text)))"),
                           {"id": profile, "account": accounts.get(label), "label": label})
                if label == "guest":
                    continue
                params = {"account": accounts[label], "profile": profile, "job": job, "conv": conversations[label]}
                db.execute(text("INSERT INTO preference_events(user_profile_id,changed_field,previous_value,new_value) "
                                "VALUES (:profile,'preferred_roles','[]','[]')"), params)
                db.execute(text("INSERT INTO saved_jobs(account_id,job_id) VALUES (:account,:job)"), params)
                db.execute(text("INSERT INTO job_applications(account_id,job_id) VALUES (:account,:job)"), params)
                db.execute(text("INSERT INTO conversations(id,account_id) VALUES (:conv,:account)"), params)
            for label, sid in sessions.items():
                if label == "admin":
                    continue
                db.execute(text("INSERT INTO auth_sessions(id,account_id,expires_at) VALUES "
                                "(:id,:account,now() + CAST(:lifetime AS interval))"), {
                    "id": sid, "account": accounts[{"expired": "a", "bootstrap": "admin"}.get(label,label)],
                    "lifetime": "-1 hour" if label == "expired" else "1 hour",
                })

        subprocess.run([sys.executable, "-m", "scripts.promote_admin", "--google-subject", subjects["admin"]], check=True)
        with owner.begin() as db:
            assert db.scalar(text("SELECT id FROM auth_sessions WHERE id=:id"), {"id": sessions["bootstrap"]}) is None
            assert db.scalar(text("SELECT details->>'database_operator' FROM admin_audit_events "
                                  "WHERE target_account_id=:id"), {"id": accounts["admin"]}) == "rolelens_admin_operator"
            db.execute(text("INSERT INTO auth_sessions(id,account_id,expires_at) "
                            "VALUES (:id,:account,now()+interval '1 hour')"),
                       {"id": sessions["admin"], "account": accounts["admin"]})

        patch.setenv("ROLELENS_AUTH_ENABLED", "1")
        service_token, demo_token = secrets.token_hex(32), secrets.token_hex(32)
        patch.setenv("ROLELENS_AUTH_SERVICE_TOKEN", service_token)
        patch.setenv("ROLELENS_DEMO_SERVICE_TOKEN", demo_token)
        guest_settings = settings.model_copy(update={"postgres_user": "rolelens_demo_reader"})
        guest_url = settings.database_url.set(username="rolelens_demo_reader", password=guest_password)
        guest_engine = create_engine(guest_url, hide_parameters=True)
        patch.setattr(public_demo, "get_engine", lambda: guest_engine)
        patch.setattr(public_demo, "get_settings", lambda: guest_settings)
        patch.setattr(public_demo, "get_agent_settings", lambda: AgentSettings.model_construct(demo_profile_id=profiles["guest"]))
        app = create_app(public=True)

        def guest_db():
            with Session(guest_engine) as db:
                yield db

        app.dependency_overrides[get_db] = guest_db
        try:
            with TestClient(app) as client:
                yield Workspace(client, accounts, profiles, conversations, sessions, job, service_token, demo_token, guest_engine)
        finally:
            for login in ("rolelens_candidate", "rolelens_admin_runtime", "rolelens_checkpoint"):
                engine = runtime_engine(login)
                engine.dispose()
            runtime_engine.cache_clear()
            account_auth._auth_engine().dispose()
            account_auth._auth_engine.cache_clear()
            guest_engine.dispose()


@dataclass
class Workspace:
    client: TestClient
    accounts: dict[str, UUID]
    profiles: dict[str, UUID]
    conversations: dict[str, UUID]
    sessions: dict[str, UUID]
    job: UUID
    service_token: str
    demo_token: str
    guest_engine: Engine

    @property
    def service(self):
        return {"Authorization": f"Bearer {self.service_token}"}

    @property
    def demo(self):
        return {"x-rolelens-demo-token": self.demo_token}

    def access(self, role, label, headers=None, **extra):
        return self.client.post(f"/api/auth/internal/access/{role}",
                                json={"session_id": str(self.sessions.get(label, uuid4())), **extra},
                                headers=self.service if headers is None else headers)

    def register_candidate(self, subject=None):
        response = self.client.post("/api/auth/internal/register", headers=self.service,
                                    json={"issuer": "https://accounts.google.com", "subject": subject or f"qa-{uuid4()}"})
        assert response.status_code == 200
        return response.json()

    def personal(self, path, account, data=None, **extra):
        session = {"session_id": account["session_id"]}
        body = session if data is None else {"payload": session, "data": data}
        return self.client.post(f"/api/auth/internal/candidate/{path}", json=body | extra, headers=self.service)


def test_verified_sessions_roles_and_guest(workspace):
    assert workspace.access("candidate", "a").status_code == 200
    assert workspace.access("candidate", "b").status_code == 200
    assert workspace.access("admin", "admin").json()["role"] == "admin"
    assert workspace.access("admin", "a").status_code == 403
    assert workspace.access("candidate", "admin").status_code == 403
    assert workspace.access("admin", "admin", workspace.demo).status_code == 404
    assert workspace.access("candidate", "b", workspace.service | {"x-account-id": "spoof"}).status_code == 403
    assert workspace.access("admin", "a", workspace.service | {"x-role": "admin"}).status_code == 403
    assert workspace.access("admin", "a", role_claim="admin").status_code == 422
    for invalid in ("invalid", "bootstrap", "disabled", "expired"):
        assert workspace.access("candidate", invalid).status_code == 401
    assert workspace.client.post("/api/auth/internal/revoke", headers=workspace.service,
                                 json={"session_id": str(workspace.sessions["b"])}).status_code == 204
    assert workspace.access("candidate", "b").status_code == 401
    assert workspace.client.get("/api/demo/profile", headers=workspace.service).status_code == 404
    assert workspace.client.get("/api/demo/profile", headers=workspace.demo).json()["preferred_roles"] == ["guest"]
    with workspace.guest_engine.connect() as guest:
        assert guest.scalar(text("SELECT count(*) FROM user_profiles")) == 1
        assert guest.scalar(text("SHOW transaction_read_only")) == "on"
    with pytest.raises(DBAPIError) as denial, workspace.guest_engine.begin() as guest:
        guest.execute(text("SET TRANSACTION READ WRITE"))
        guest.execute(text("UPDATE user_profiles SET preferred_roles='[]'"))
    assert denial.value.orig.sqlstate == "42501"


def test_candidate_private_data_and_pool_reset(workspace):
    engine = runtime_engine("rolelens_candidate")
    tables = ("user_profiles", "preference_events", "saved_jobs", "job_applications", "conversations")
    with engine.begin() as connection:
        pid = connection.scalar(text("SELECT pg_backend_pid()"))
        configure_account(connection, workspace.accounts["a"])
        for table in tables:
            assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 1
        assert connection.scalar(text("SELECT id FROM user_profiles")) == workspace.profiles["a"]
        assert connection.execute(text("UPDATE user_profiles SET preferred_roles='[]' WHERE id=:id"),
                                  {"id": workspace.profiles["b"]}).rowcount == 0
        assert connection.execute(text("UPDATE job_applications SET status='withdrawn' WHERE account_id=:id"),
                                  {"id": workspace.accounts["b"]}).rowcount == 0
        assert connection.execute(text("UPDATE conversations SET updated_at=now() WHERE id=:id"),
                                  {"id": workspace.conversations["b"]}).rowcount == 0
        assert connection.execute(text("DELETE FROM saved_jobs WHERE account_id=:id"),
                                  {"id": workspace.accounts["b"]}).rowcount == 0
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT pg_backend_pid()")) == pid
        for table in tables:
            assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        configure_account(connection, "malformed")
        assert connection.scalar(text("SELECT count(*) FROM user_profiles")) == 0
        configure_account(connection, workspace.accounts["b"])
        assert connection.scalar(text("SELECT id FROM user_profiles")) == workspace.profiles["b"]
        connection.rollback()
    with engine.begin() as connection:
        assert connection.scalar(text("SELECT pg_backend_pid()")) == pid
        assert connection.scalar(text("SELECT count(*) FROM user_profiles")) == 0

    other = {"id": workspace.accounts["b"], "job": workspace.job, "profile": workspace.profiles["b"]}
    for statement in (
        "INSERT INTO saved_jobs(account_id,job_id) VALUES (:id,:job)",
        "INSERT INTO preference_events(user_profile_id,changed_field,previous_value,new_value) VALUES (:profile,'skills','[]','[]')",
        "UPDATE user_accounts SET role='admin' WHERE id=:id",
        "UPDATE user_accounts SET google_subject='forged', status='disabled' WHERE id=:id",
        "SELECT rolelens_private.promote_admin(:id,NULL)",
        "UPDATE user_profiles SET account_id=:id",
    ):
        with pytest.raises(DBAPIError) as denial, engine.begin() as connection:
            configure_account(connection, workspace.accounts["a"])
            connection.execute(text(statement), other)
        assert denial.value.orig.sqlstate == "42501"


def test_legacy_routes_cannot_access_owned_profiles(workspace):
    client = TestClient(create_app())
    owned = str(workspace.profiles["b"])
    legacy = str(workspace.profiles["guest"])
    assert client.get(f"/api/profiles/{legacy}").status_code == 200
    assert client.get(f"/api/profiles/{owned}").status_code == 404
    assert client.get(f"/api/profiles/{owned}/history").status_code == 404
    for profile_id in (legacy, owned):
        assert client.patch(f"/api/profiles/{profile_id}", json={"preferred_roles": ["Changed"]}).status_code == 403
    assert client.post("/api/jobs/search/personalized", json={"profile_id": owned, "query": "Python"}).status_code == 404


@pytest.mark.parametrize(("login", "label", "table"), [
    ("rolelens_candidate", "a", "public.user_profiles"),
    ("rolelens_admin_runtime", "admin", "public.admin_audit_events"),
    ("rolelens_checkpoint", "a", "rolelens_v2_checkpoints.checkpoints"),
])
def test_runtime_identities_cannot_disable_row_security_or_create_objects(workspace, login, label, table):
    engine = runtime_engine(login)
    for commands in (("CREATE SCHEMA forbidden_rbac",), ("CREATE TEMP TABLE forbidden_rbac(id int)",),
                     ("SET LOCAL row_security=off", f"SELECT count(*) FROM {table}")):
        with pytest.raises(DBAPIError) as denial, engine.begin() as connection:
            configure_account(connection, workspace.accounts[label])
            for command in commands:
                connection.execute(text(command))
        assert denial.value.orig.sqlstate == "42501"


def test_checkpoint_thread_isolation(workspace):
    from langgraph.checkpoint.base import empty_checkpoint

    for label in ("a", "b"):
        with owned_checkpoint(workspace.accounts[label], workspace.conversations[label]) as thread:
            checkpoint = empty_checkpoint()
            checkpoint["channel_values"] = {"results": ["Python"]}
            checkpoint["channel_versions"] = {"results": "1"}
            saved = thread.saver.put(thread.config, checkpoint, {}, {"results": "1"})
            thread.saver.put_writes(saved, [("results", ["Python"])], "search")
            assert thread.saver.get_tuple(thread.config) is not None
    with pytest.raises(HTTPException) as missing:
        with owned_checkpoint(workspace.accounts["a"], workspace.conversations["b"]):
            pytest.fail("Another account's checkpoint was opened")
    assert missing.value.status_code == 404
    engine = runtime_engine("rolelens_checkpoint")
    thread_a = f"rolelens:{workspace.profiles['a']}:{workspace.conversations['a']}"
    thread_b = f"rolelens:{workspace.profiles['b']}:{workspace.conversations['b']}"
    insert_rows = {
        "checkpoints": "(thread_id, checkpoint_id, checkpoint) VALUES (:id, 'test', '{}')",
        "checkpoint_blobs": "(thread_id, channel, version, type) VALUES (:id, 'test', '1', 'empty')",
        "checkpoint_writes": "(thread_id, checkpoint_id, task_id, idx, channel, blob) "
                             "VALUES (:id, 'test', 'task', 0, 'test', ''::bytea)",
    }
    with engine.begin() as connection:
        for table in insert_rows:
            assert connection.scalar(text(f"SELECT count(*) FROM rolelens_v2_checkpoints.{table}")) == 0
        configure_account(connection, workspace.accounts["a"])
        for table in insert_rows:
            assert connection.scalars(text(f"SELECT thread_id FROM rolelens_v2_checkpoints.{table}")).all() == [thread_a]
    for table, row in insert_rows.items():
        with pytest.raises(DBAPIError) as denial, engine.begin() as connection:
            configure_account(connection, workspace.accounts["a"])
            connection.execute(text(f"INSERT INTO rolelens_v2_checkpoints.{table} {row}"), {"id": thread_b})
        assert denial.value.orig.sqlstate == "42501"


def test_first_profile_access_is_concurrent_and_skip_persists(workspace):
    account = workspace.register_candidate()
    with ThreadPoolExecutor(max_workers=4) as workers:
        replies = list(workers.map(lambda _: workspace.personal("profile", account), range(4)))
    assert all(reply.status_code == 200 for reply in replies)
    empty = replies[0].json()
    assert {reply.json()["id"] for reply in replies} == {empty["id"]}
    for field in ("preferred_roles", "candidate_skills", "location_preferences", "work_mode_preferences"):
        assert empty[field] == []
    assert empty["constraints"] == {} and empty["onboarding_completed_at"] is None
    skipped = workspace.personal("profile/update", account, {})
    assert skipped.status_code == 200 and not skipped.json()["changed"]
    assert workspace.personal("profile", account).json()["onboarding_completed_at"] is not None
    assert workspace.personal("history", account).json() == []
    with get_engine().connect() as owner:
        assert owner.scalar(text("SELECT count(*) FROM user_profiles WHERE account_id=:id"), {"id": account["account_id"]}) == 1


def test_personal_edit_history_validation_and_isolation(workspace):
    a, b = workspace.register_candidate(), workspace.register_candidate()
    patch = {
        "preferred_roles": ["Backend Engineer"], "candidate_skills": ["Postgres", " Python ", "python"],
        "location_preferences": ["Bengaluru, India"], "work_mode_preferences": ["Remote"],
        "constraints": {"employment_types": ["FULL TIME"], "hard_constraints": {"locations": ["Bengaluru"]}},
    }
    saved = workspace.personal("profile/update", a, patch)
    assert saved.status_code == 200
    profile = saved.json()["profile"]
    assert saved.json()["changed"] and workspace.personal("profile", a).json() == profile
    assert profile["candidate_skills"] == ["postgresql", "python"]
    assert profile["work_mode_preferences"] == ["remote"]
    assert profile["constraints"]["employment_types"] == ["full-time"]
    b_profile = workspace.personal("profile", b).json()
    assert b_profile["id"] != profile["id"] and b_profile["candidate_skills"] == []
    assert workspace.personal("history", b).json() == []
    events = workspace.personal("history", a).json()
    assert {event["changed_field"] for event in events} == set(patch)
    assert len({event["changed_at"] for event in events}) == 1
    assert all(event["user_profile_id"] == profile["id"] for event in events)

    for invalid in (
        {"candidate_skills": [""]}, {"constraints": {"account_id": a["account_id"]}},
        {"constraints": {"hard_constraints": {"work_modes": ["remote"]}}, "preferred_roles": ["Changed"]},
        {"profile_id": b_profile["id"], "candidate_skills": ["Cobol"]},
    ):
        assert workspace.personal("profile/update", a, invalid).status_code == 422
    assert workspace.personal("profile/update", a, {}, profile_id=b_profile["id"]).status_code == 422
    assert workspace.personal(f"profile?profile_id={b_profile['id']}", a).status_code == 422
    assert workspace.personal("profile", a).json() == profile
    assert workspace.personal("history", a).json() == events
    assert workspace.personal("profile", b).json() == b_profile


def test_candidate_routes_deny_guest_admin_and_disabled_accounts(workspace):
    for action, data in (("profile", None), ("profile/update", {}), ("history", None),
                         ("recommendations", {"query": "Python"})):
        disabled = {"session_id": str(workspace.sessions["disabled"])}
        admin = {"session_id": str(workspace.sessions["admin"])}
        assert workspace.personal(action, disabled, data).status_code == 401
        assert workspace.personal(action, admin, data).status_code == 403
        assert workspace.client.post(f"/api/auth/internal/candidate/{action}", json={}, headers=workspace.demo).status_code == 404
    assert workspace.client.patch("/api/demo/profile", json={"candidate_skills": ["Injected"]}, headers=workspace.demo).status_code == 405
    assert workspace.client.get("/api/demo/profile", headers=workspace.demo).json()["preferred_roles"] == ["guest"]


def test_candidate_recommendations_use_owned_skills_and_hard_constraints(workspace, monkeypatch):
    titles = ["Quartzscope Python Engineer", "Quartzscope Java Engineer"]
    if os.environ.get("ROLELENS_EMBEDDING_BACKEND") == "onnx":
        vectors = encode_job_documents(titles)
    else:
        vector = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
        monkeypatch.setattr(semantic, "encode_search_query", lambda _: vector)
        vectors = [vector, vector]
    with Session(get_engine()) as owner, owner.begin():
        fixture_ids = ("qa-candidate-quartz-python", "qa-candidate-quartz-java")
        owner.execute(delete(Job).where(Job.source == SYNTHETIC_SOURCE, Job.source_job_id.in_(fixture_ids)))
        for source_id, title, skills, mode, employment, vector in zip(
            fixture_ids, titles, (["python", "fastapi"], ["java", "spring"]), ("remote", "hybrid"),
            ("internship", "contract"), vectors, strict=True,
        ):
            owner.add(Job(source=SYNTHETIC_SOURCE, source_job_id=source_id, title=title,
                          company="Fictional QA", description="Quartzscope development", required_skills=skills,
                          work_mode=mode, employment_type=employment, embedding=vector))

    a, b = workspace.register_candidate(), workspace.register_candidate()
    assert workspace.personal("profile/update", a, {"candidate_skills": ["Python"]}).status_code == 200
    assert workspace.personal("profile/update", b, {"candidate_skills": ["Java"]}).status_code == 200
    options = {"query": "Quartzscope", "include_exclusions": True}
    for account, title, matched, missing in zip((a, b), titles, ("python", "java"), ("fastapi", "spring"), strict=True):
        response = workspace.personal("recommendations", account, options)
        assert response.status_code == 200
        assert "profile_id" not in response.json()
        top = response.json()["results"][0]
        assert top["title"] == title and top["is_synthetic"]
        assert top["semantic_rank"] and top["keyword_rank"] and top["rrf_score"] > 0
        assert top["explanation"]["matched_required_skills"] == [matched]
        assert top["explanation"]["required_skills_not_listed"] == [missing]
    policy = {"work_modes": ["remote"], "employment_types": ["internship"]}
    assert workspace.personal("profile/update", a, {"constraints": {"hard_constraints": policy}}).status_code == 200
    restricted = workspace.personal("recommendations", a, options).json()
    assert [job["title"] for job in restricted["results"]] == [titles[0]]
    assert set(restricted["evaluated_constraints"]) == {"active", "work_mode", "employment_type"}
    assert workspace.personal("recommendations", b, options | {"profile_id": str(uuid4())}).status_code == 422


def _assistant_model(monkeypatch, *responses):
    model = Mock()
    planner = model.bind_tools.return_value
    planner.invoke.side_effect = responses
    monkeypatch.setattr(service, "get_chat_model", lambda _: model)
    return planner


def _tool(name, **arguments):
    return AIMessage(content="", tool_calls=[{"name": name, "args": arguments, "id": str(uuid4())}])


@pytest.fixture
def assistant_budget(monkeypatch):
    monkeypatch.setattr(limits, "_requests", deque())
    clock = count(100_000, 61)
    monkeypatch.setattr(limits, "monotonic", lambda: next(clock))


@pytest.fixture
def assistant_job(workspace, monkeypatch):
    job_id = uuid4()
    vector = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
    with Session(get_engine()) as owner, owner.begin():
        owner.add(Job(id=job_id, source=SYNTHETIC_SOURCE, source_job_id=str(job_id), title="Assisttest Python Intern",
                      company="Fictional QA", description="Assisttest Python development", required_skills=["python"],
                      work_mode="remote", employment_type="internship", embedding=vector))
    monkeypatch.setattr(semantic, "encode_search_query", lambda _: vector)
    try:
        yield job_id
    finally:
        with get_engine().begin() as owner:
            owner.execute(delete(Job).where(Job.id == job_id))


def test_personal_assistant_tools_and_conversation_lifecycle(workspace, monkeypatch, assistant_budget, assistant_job):
    subject = f"fixture-{uuid4()}"
    a, b = workspace.register_candidate(subject), workspace.register_candidate()
    assert workspace.personal("profile/update", a, {"candidate_skills": ["python"]}).status_code == 200
    assert workspace.personal("profile/update", b, {"candidate_skills": ["java"]}).status_code == 200
    job_id = assistant_job
    planner = _assistant_model(
        monkeypatch, _tool("get_profile"), _tool("get_profile"), _tool("search_jobs", query="Assisttest", limit=5),
        _tool("explain_match", job_id=str(job_id)), _tool("update_preferences", candidate_skills=["postgresql"]),
        _tool("update_preferences", candidate_skills=["cobol"]), _tool("get_profile", profile_id=str(uuid4())),
    )

    def ask(account, message, conversation=None):
        response = workspace.personal("assistant/chat", account, {"conversation_id": conversation, "message": message})
        assert response.status_code == 200, response.text
        return response.json()

    first = ask(a, "Show my profile")
    second = ask(b, "Show my profile")
    a_id, b_id = first["conversation_id"], second["conversation_id"]
    assert "python" in first["assistant_response"] and "java" not in first["assistant_response"]
    assert "java" in second["assistant_response"] and "python" not in second["assistant_response"]
    search = ask(a, "Find Assisttest jobs", a_id)
    assert search["tools_invoked"] == ["search_jobs"]
    hit = next(job for job in search["recommendations"] if job["job_id"] == str(job_id))
    assert hit["explanation"]["matched_required_skills"] == ["python"]
    explained = ask(a, "Why did you recommend that job?", a_id)
    assert explained["match_explanation"]["job_id"] == str(job_id)
    assert str(job_id) in str(planner.invoke.call_args.args[0])
    saved = ask(a, "Set my skills to postgresql", a_id)
    assert saved["error"] is None and saved["tools_invoked"] == ["update_preferences"]
    assert workspace.personal("profile", a).json()["candidate_skills"] == ["postgresql"]
    rejected = ask(a, "Show my skills", a_id)
    assert rejected["error"]["code"] == "clarification_required"
    assert ask(a, "Show my profile", a_id)["error"]["code"] == "tool_limit_reached"
    assert workspace.personal("profile", b).json()["candidate_skills"] == ["java"]
    assert [event["new_value"] for event in workspace.personal("history", a).json()] == [["python"], ["postgresql"]]

    renamed = workspace.personal("assistant/rename", a, {"conversation_id": a_id, "title": "Internship search"})
    assert renamed.status_code == 200 and renamed.json()["title"] == "Internship search"
    assert [row["id"] for row in workspace.personal("assistant/list", a, {}).json()["conversations"]] == [a_id]
    for action, data in (("history", {}), ("chat", {"message": "Show profile"}), ("rename", {"title": "Other"}), ("delete", {})):
        assert workspace.personal(f"assistant/{action}", a, {"conversation_id": b_id, **data}).status_code == 404
    assert workspace.personal("assistant/chat", a, {"message": "Show profile", "account_id": b["account_id"]}).status_code == 422
    assert workspace.personal("assistant/history", {"session_id": str(workspace.sessions["disabled"])},
                              {"conversation_id": a_id}).status_code == 401
    assert workspace.client.post("/api/auth/internal/revoke", headers=workspace.service,
                                 json={"session_id": a["session_id"]}).status_code == 204
    assert workspace.personal("assistant/history", a, {"conversation_id": a_id}).status_code == 401
    signed_in_again = workspace.register_candidate(subject)
    assert signed_in_again["account_id"] == a["account_id"] and signed_in_again["session_id"] != a["session_id"]
    a = signed_in_again

    # Recycle the runtime pool and load from PostgreSQL in a fresh application.
    runtime_engine("rolelens_checkpoint").dispose()
    with TestClient(create_app(public=True)) as restarted:
        response = restarted.post("/api/auth/internal/candidate/assistant/history", headers=workspace.service,
                                  json={"payload": {"session_id": a["session_id"]}, "data": {"conversation_id": a_id}})
        assert response.status_code == 200 and len(response.json()["messages"]) == 12
    with owned_checkpoint(UUID(a["account_id"]), UUID(a_id)):
        assert workspace.personal("assistant/delete", a, {"conversation_id": a_id}).status_code == 409
    assert workspace.personal("assistant/delete", a, {"conversation_id": a_id}).status_code == 204
    assert workspace.personal("assistant/history", a, {"conversation_id": a_id}).status_code == 404
    assert workspace.personal("assistant/history", b, {"conversation_id": b_id}).status_code == 200
    with get_engine().connect() as owner:
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            assert owner.scalar(text(f"SELECT count(*) FROM rolelens_v2_checkpoints.{table} WHERE thread_id LIKE :suffix"),
                                {"suffix": f"%:{a_id}"}) == 0


def test_assistant_failure_rolls_back_preference_and_preserves_history(workspace, monkeypatch, assistant_budget):
    account = workspace.register_candidate()
    _assistant_model(monkeypatch, _tool("get_profile"), _tool("update_preferences", candidate_skills=["python"]), RuntimeError())
    created = workspace.personal("assistant/chat", account, {"message": "Show my profile"}).json()
    thread = {"conversation_id": created["conversation_id"]}
    before = workspace.personal("assistant/history", account, thread).json()

    def reject_checkpoint(*_args, **_kwargs):
        raise RuntimeError("QA checkpoint write failure")

    with monkeypatch.context() as patch:
        patch.setattr(PostgresSaver, "put", reject_checkpoint)
        response = workspace.personal("assistant/chat", account, thread | {"message": "Set my skills to python"})
        assert response.status_code == 503
    assert workspace.personal("profile", account).json()["candidate_skills"] == []
    assert workspace.personal("history", account).json() == []
    assert workspace.personal("assistant/history", account, thread).json() == before
    assert workspace.personal("assistant/chat", account, thread | {"message": "Show my profile"}).status_code == 503
    assert workspace.personal("assistant/history", account, thread).json() == before
    assert workspace.personal("profile", account).status_code == 200


def test_assistant_rate_limits_are_shared_with_guest(workspace, monkeypatch):
    monkeypatch.setattr(limits, "_requests", deque())
    monkeypatch.setattr(limits, "monotonic", lambda: 100_000)
    a, b = workspace.register_candidate(), workspace.register_candidate()
    _assistant_model(monkeypatch, *(_tool("get_profile") for _ in range(3)))
    for _ in range(2):
        assert workspace.personal("assistant/chat", a, {"message": "Show my profile"}).status_code == 200
    assert workspace.personal("assistant/chat", a, {"message": "Show my profile"}).status_code == 429
    with limits.admit_turn():
        assert workspace.personal("assistant/chat", b, {"message": "Show my profile"}).status_code == 429
    assert workspace.personal("assistant/chat", b, {"message": "Show my profile"}).status_code == 200
    guest = workspace.client.post("/api/demo/chat", json={"message": "Show the demo profile"}, headers=workspace.demo)
    assert guest.status_code == 429
    assert workspace.client.get("/api/demo/profile", headers=workspace.demo).status_code == 200
    limits._requests.clear()
    limits._requests.extend((99_000, UUID(a["account_id"])) for _ in range(12))
    assert workspace.personal("assistant/chat", a, {"message": "Show my profile"}).status_code == 429


def test_candidate_assistant_bounds_and_pages_history(workspace):
    account = workspace.register_candidate()
    owner_id = UUID(account["account_id"])
    assert workspace.personal("profile", account).status_code == 200
    with Session(get_engine()) as owner, owner.begin():
        owner.add_all(Conversation(account_id=owner_id) for _ in range(23))
    first = workspace.personal("assistant/list", account, {}).json()
    second = workspace.personal("assistant/list", account, {"before": first["next_cursor"]}).json()
    assert len(first["conversations"]) == 20 and len(second["conversations"]) == 3
    assert second["next_cursor"] is None
    ids = [row["id"] for page in (first, second) for row in page["conversations"]]
    assert len(set(ids)) == 23
    with owned_checkpoint(owner_id, UUID(ids[0])) as thread:
        checkpoint = empty_checkpoint()
        checkpoint["channel_values"] = {
            "messages": [message for i in range(40) for message in
                         (HumanMessage(content=f"Question {i}"), AIMessage(content=f"Answer {i}"))],
            "turn_complete": True,
        }
        checkpoint["channel_versions"] = {"messages": "1", "turn_complete": "1"}
        thread.saver.put(thread.config, checkpoint, {}, checkpoint["channel_versions"])
    data = {"conversation_id": ids[0]}
    recent = workspace.personal("assistant/history", account, data).json()
    older = workspace.personal("assistant/history", account, data | {"offset": recent["next_offset"]}).json()
    assert len(recent["messages"]) == len(older["messages"]) == 20
    assert recent["messages"][-1]["content"] == "Answer 39"
    assert older["messages"][-1]["content"] == "Answer 29"
    assert workspace.personal("assistant/chat", account, data | {"message": "Show my profile"}).status_code == 409
    assert workspace.personal("assistant/chat", account, {"message": "a" * 501}).status_code == 422


def test_bookmarks_are_idempotent_owned_and_persistent(workspace):
    subject = f"bookmarks-{uuid4()}"
    a, b = workspace.register_candidate(subject), workspace.register_candidate()
    assert workspace.personal("bookmarks/list", a, {}).json() == {"items": [], "next_cursor": None}
    job_id = str(workspace.job)
    item = {"job_id": job_id}
    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(lambda _: workspace.personal("bookmarks/save", a, item), range(4)))
    assert all(reply.status_code == 200 and reply.json() == {"saved": True} for reply in replies)
    page = workspace.personal("bookmarks/list", a, {}).json()
    assert [row["job"]["id"] for row in page["items"]] == [job_id]
    assert page["items"][0]["job"]["is_synthetic"]
    assert workspace.personal("bookmarks/status", b, {"job_ids": [job_id]}).json() == {"saved_ids": []}
    assert workspace.personal("bookmarks/remove", b, item).json() == {"saved": False}
    assert workspace.personal("bookmarks/list", b, {"before": job_id}).status_code == 404
    assert workspace.personal("bookmarks/save", b, item | {"account_id": a["account_id"]}).status_code == 422
    assert workspace.personal("bookmarks/save", {"session_id": str(workspace.sessions["disabled"])}, item).status_code == 401
    assert workspace.client.post("/api/auth/internal/candidate/bookmarks/save", json={}, headers=workspace.demo).status_code == 404
    assert workspace.client.post("/api/auth/internal/revoke", headers=workspace.service,
                                 json={"session_id": a["session_id"]}).status_code == 204
    assert workspace.personal("bookmarks/list", a, {}).status_code == 401
    a = workspace.register_candidate(subject)
    runtime_engine("rolelens_candidate").dispose()
    with TestClient(create_app(public=True)) as restarted:
        status = restarted.post("/api/auth/internal/candidate/bookmarks/status", headers=workspace.service,
                                json={"payload": {"session_id": a["session_id"]}, "data": {"job_ids": [job_id]}})
        assert status.json() == {"saved_ids": [job_id]}
    for _ in range(2):
        assert workspace.personal("bookmarks/remove", a, item).json() == {"saved": False}
    assert workspace.personal("bookmarks/list", a, {}).json()["items"] == []


def test_bookmark_pagination_eligibility_and_inactive_retention(workspace):
    account = workspace.register_candidate()
    ids = [uuid4() for _ in range(14)]
    with Session(get_engine()) as owner, owner.begin():
        owner.add_all(Job(id=job, title=f"Bookmark QA {index}", company="Fictional QA", description="Python testing",
                          source=SYNTHETIC_SOURCE, source_job_id=str(job), work_mode="remote" if index else "onsite",
                          required_skills=["python", "fastapi"]) for index, job in enumerate(ids))
    try:
        profile = {"candidate_skills": ["Python"], "constraints": {"hard_constraints": {"work_modes": ["remote"]}}}
        assert workspace.personal("profile/update", account, profile).status_code == 200
        assert workspace.personal("bookmarks/save", account, {"job_id": str(ids[0])}).status_code == 409
        assert workspace.personal("bookmarks/save", account, {"job_id": str(uuid4())}).status_code == 404
        assert workspace.personal("bookmarks/save", account, {"job_id": "invalid"}).status_code == 422
        for job in ids[1:]:
            assert workspace.personal("bookmarks/save", account, {"job_id": str(job)}).status_code == 200
        with get_engine().begin() as owner:
            owner.execute(text("UPDATE jobs SET is_active=false WHERE id IN (:saved,:never_saved)"),
                          {"saved": ids[-1], "never_saved": ids[0]})
        assert workspace.personal("bookmarks/save", account, {"job_id": str(ids[-1])}).json() == {"saved": True}
        assert workspace.personal("bookmarks/save", account, {"job_id": str(ids[0])}).status_code == 409
        first = workspace.personal("bookmarks/list", account, {}).json()
        second = workspace.personal("bookmarks/list", account, {"before": first["next_cursor"]}).json()
        assert len(first["items"]) == 12 and len(second["items"]) == 1 and second["next_cursor"] is None
        combined = first["items"] + second["items"]
        assert {row["job"]["id"] for row in combined} == set(map(str, ids[1:]))
        inactive = next(row for row in combined if row["job"]["id"] == str(ids[-1]))
        assert not inactive["job"]["is_active"]
        assert inactive["matched_skills"] == ["python"] and inactive["missing_skills"] == ["fastapi"]
    finally:
        with get_engine().begin() as owner:
            owner.execute(delete(SavedJob).where(SavedJob.job_id.in_(ids)))
            owner.execute(delete(Job).where(Job.id.in_(ids)))


def test_application_tracker_persistence_statuses_filters_and_isolation(workspace):
    subject = f"tracker-{uuid4()}"
    a, b = workspace.register_candidate(subject), workspace.register_candidate()
    item = {"job_id": str(workspace.job)}
    assert workspace.personal("bookmarks/save", a, item).status_code == 200
    with ThreadPoolExecutor(max_workers=4) as pool:
        replies = list(pool.map(lambda _: workspace.personal("applications/create", a, item), range(4)))
    assert all(reply.status_code == 200 for reply in replies)
    catalog = replies[0].json()
    assert {reply.json()["id"] for reply in replies} == {catalog["id"]}
    assert catalog["is_synthetic"] and catalog["job_id"] == item["job_id"]
    assert workspace.personal("bookmarks/remove", a, item).status_code == 200
    assert workspace.personal("applications/list", a, {}).json()["total"] == 1
    payload = {"company": "QA External", "title": "Backend Engineer", "external_url": "https://example.test/apply",
               "applied_on": "2026-12-01", "deadline": "2027-01-14", "next_event_on": "2027-01-05",
               "notes": "<script>QA plain text</script>"}
    created = workspace.personal("applications/create", a, payload)
    assert created.status_code == 200, created.text
    external = created.json()
    assert external["job_id"] is None and not external["is_synthetic"]
    assert all(external[key] == value for key, value in payload.items())
    assert workspace.personal("applications/create", a, payload).json()["id"] != external["id"]
    for status in ("planned", "applied", "assessment", "interviewing", "offer", "accepted", "rejected", "withdrawn"):
        assert workspace.personal("applications/edit", a, {"id": external["id"], "status": status}).json()["status"] == status
    assert workspace.personal("applications/edit", a, {"id": external["id"], "deadline": None, "notes": "Updated"}).json()["deadline"] is None
    filtered = workspace.personal("applications/list", a, {"search": "qa external", "status": "withdrawn"}).json()
    assert filtered["total"] == 1 and filtered["items"][0]["notes"] == "Updated"
    for _ in range(12):
        assert workspace.personal("applications/create", a, {"company": "QA Page", "title": "Test Role"}).status_code == 200
    page_one = workspace.personal("applications/list", a, {"page": 1}).json()
    page_two = workspace.personal("applications/list", a, {"page": 2}).json()
    assert page_one["total"] == 15 and len(page_one["items"]) == 12 and len(page_two["items"]) == 3
    assert {row["id"] for row in page_one["items"]}.isdisjoint(row["id"] for row in page_two["items"])
    assert workspace.personal("applications/stats", a, {}).json() == {"planned": 14, "withdrawn": 1}
    assert workspace.personal("applications/list", b, {}).json()["total"] == 0
    for action in ("edit", "delete"):
        assert workspace.personal(f"applications/{action}", b, {"id": external["id"]}).status_code == 404
    for invalid in (payload | {"external_url": "javascript:alert(1)"}, payload | {"external_url": "https://user:pass@example.test"},
                    payload | {"deadline": "2027-02-31"}, payload | {"account_id": b["account_id"]}, {}):
        assert workspace.personal("applications/create", a, invalid).status_code == 422
    assert workspace.personal("applications/create", a, {"job_id": str(uuid4())}).status_code == 404
    assert workspace.personal("applications/list", {"session_id": str(workspace.sessions["disabled"])}, {}).status_code == 401
    assert workspace.client.post("/api/auth/internal/candidate/applications/create", json={}, headers=workspace.demo).status_code == 404
    assert workspace.client.post("/api/auth/internal/revoke", headers=workspace.service,
                                 json={"session_id": a["session_id"]}).status_code == 204
    a = workspace.register_candidate(subject)
    runtime_engine("rolelens_candidate").dispose()
    with TestClient(create_app(public=True)) as restarted:
        read = restarted.post("/api/auth/internal/candidate/applications/stats", headers=workspace.service,
                              json={"payload": {"session_id": a["session_id"]}, "data": {}})
        assert read.json() == {"planned": 14, "withdrawn": 1}
    assert workspace.personal("applications/delete", a, {"id": external["id"]}).status_code == 204
    assert workspace.personal("applications/stats", a, {}).json() == {"planned": 14}


def admin_call(workspace, action, data=None, label="admin", headers=None):
    return workspace.client.post(f"/api/auth/internal/admin/{action}",
                                 json={"payload": {"session_id": str(workspace.sessions[label])}, "data": data or {}},
                                 headers=workspace.service if headers is None else headers)


def test_admin_overview_accounts_and_direct_permissions(workspace, monkeypatch):
    actor = workspace.accounts["admin"]
    subject = f"admin-qa-{uuid4()}"
    candidate = workspace.register_candidate(subject)
    db_admin = runtime_engine("rolelens_admin_runtime")
    monkeypatch.setattr(limits, "_requests", deque([(100, UUID(candidate["account_id"])), (168, None)]))
    monkeypatch.setattr(limits, "monotonic", lambda: 170)
    with get_engine().connect() as owner:
        expected = owner.execute(text("""
            SELECT (SELECT count(*) FROM user_accounts) AS accounts,
                (SELECT count(*) FROM user_accounts WHERE role='candidate' AND status='active') AS active_candidates,
                (SELECT count(*) FROM user_accounts WHERE role='candidate' AND status='disabled') AS disabled_candidates,
                (SELECT count(*) FROM jobs) AS jobs, (SELECT count(*) FROM jobs WHERE is_active) AS active_jobs,
                (SELECT count(*) FROM jobs WHERE NOT is_active) AS inactive_jobs,
                (SELECT count(*) FROM saved_jobs) AS saved_jobs,
                (SELECT count(*) FROM job_applications) AS applications
        """)).mappings().one()
    overview = admin_call(workspace, "overview")
    assert overview.status_code == 200, overview.text
    assert overview.json()["counts"] == dict(expected)
    assert overview.json()["backend"] == overview.json()["database"] == "healthy"
    assert overview.json()["pgvector"] == "available"
    assert overview.json()["ai"]["last_minute"] == 1 and overview.json()["ai"]["last_day"] == 2
    listing = admin_call(workspace, "accounts", {"search": candidate["account_id"], "status": "active"}).json()
    assert len(listing["items"]) == 1
    assert set(listing["items"][0]) == {"id", "status", "created_at"}
    assert admin_call(workspace, "accounts", {"search": str(actor)}).json()["items"] == []
    with get_engine().connect() as owner:
        candidate_count = owner.scalar(text("SELECT count(*) FROM user_accounts WHERE role='candidate'"))
    first = admin_call(workspace, "accounts").json()
    assert len(first["items"]) == min(20, candidate_count)
    if first["has_more"]:
        second = admin_call(workspace, "accounts", {"page": 2}).json()
        assert len(second["items"]) == min(20, candidate_count - 20)
        assert {row["id"] for row in first["items"]}.isdisjoint(row["id"] for row in second["items"])

    with db_admin.begin() as db:
        assert db.scalar(text("SELECT rolelens_private.admin_totals()")) is None
        assert db.scalar(text("SELECT count(*) FROM jobs")) == 0
        configure_account(db, workspace.accounts["a"])
        assert db.scalar(text("SELECT rolelens_private.admin_totals()")) is None
    forbidden = (
        "SELECT notes FROM job_applications", "SELECT title FROM conversations",
        "SELECT * FROM rolelens_v2_checkpoints.checkpoints", "SELECT google_subject FROM user_accounts",
        "SELECT * FROM user_profiles", "SELECT * FROM saved_jobs", "SELECT * FROM preference_events",
        "SELECT * FROM auth_sessions", "UPDATE user_accounts SET role='admin'",
        "UPDATE admin_audit_events SET action='forged'", "DELETE FROM admin_audit_events",
        "INSERT INTO admin_audit_events(action) VALUES ('forged')", "DELETE FROM jobs",
    )
    for statement in forbidden:
        with pytest.raises(DBAPIError) as denied, db_admin.begin() as db:
            configure_account(db, actor)
            db.execute(text(statement))
        assert denied.value.orig.sqlstate == "42501"

    candidate_id = UUID(candidate["account_id"])
    status_data = {"id": str(candidate_id), "status": "disabled"}
    with pytest.raises(RuntimeError, match="rollback"), db_admin.begin() as db:
        configure_account(db, actor)
        assert db.scalar(text("SELECT rolelens_private.admin_candidate_status(:id, 'disabled')"), {"id": candidate_id})
        raise RuntimeError("rollback")
    assert workspace.personal("profile", candidate).status_code == 200
    assert admin_call(workspace, "account-status", status_data | {"id": str(actor)}).status_code == 404
    assert admin_call(workspace, "account-status", status_data | {"role": "admin"}).status_code == 422
    for _ in range(2):
        assert admin_call(workspace, "account-status", status_data).status_code == 200
    assert workspace.personal("profile", candidate).status_code == 401
    with pytest.raises(DBAPIError) as denied, account_auth._auth_engine().begin() as db:
        db.execute(text("INSERT INTO auth_sessions(account_id, expires_at) VALUES (:id, now() + interval '1 hour')"),
                   {"id": candidate_id})
    assert denied.value.orig.sqlstate == "RL001"
    assert admin_call(workspace, "account-status", status_data | {"status": "active"}).status_code == 200
    assert workspace.personal("profile", candidate).status_code == 401
    assert workspace.personal("profile", workspace.register_candidate(subject)).status_code == 200
    events = admin_call(workspace, "audit").json()["items"]
    actions = [event["action"] for event in events if event["target_account_id"] == str(candidate_id)]
    assert sorted(actions) == ["account.disable", "account.reactivate"]
    assert all(event["actor_account_id"] == str(actor) for event in events if event["target_account_id"] == str(candidate_id))


@pytest.fixture
def admin_catalog_slug(workspace):
    slug = f"adminprobe{uuid4().hex[:10]}"
    try:
        yield slug
    finally:
        with get_engine().begin() as owner:
            job = owner.scalar(text("SELECT id FROM jobs WHERE source='qa-board' AND source_job_id=:id"), {"id": slug})
            if job is not None:
                owner.execute(text("DELETE FROM saved_jobs WHERE job_id=:id"), {"id": job})
                owner.execute(text("DELETE FROM job_applications WHERE job_id=:id"), {"id": job})
                owner.execute(text("DELETE FROM jobs WHERE id=:id"), {"id": job})


def test_admin_catalog_audit_embeddings_and_guest_isolation(workspace, admin_catalog_slug):
    candidate = workspace.register_candidate()
    slug = admin_catalog_slug
    job_fields = {"source": "qa-board", "source_job_id": slug, "title": f"{slug} Engineer", "company": "QA Company",
                  "description": "Python and PostgreSQL test role", "location": "Bengaluru", "work_mode": "Remote",
                  "employment_type": "Full Time", "required_skills": ["Postgres", "python"],
                  "preferred_skills": ["Docker"], "is_active": True}
    audit_count = text("SELECT count(*) FROM admin_audit_events WHERE actor_account_id=:id AND action='job.create'")
    actor = {"id": workspace.accounts["admin"]}
    with get_engine().connect() as owner:
        previous_creates = owner.scalar(audit_count, actor)
    created = admin_call(workspace, "job-create", job_fields)
    assert created.status_code == 200, created.text
    job = created.json()
    job_id = {"id": job["id"]}
    bookmark = {"job_id": job["id"]}
    assert job["required_skills"] == ["postgresql", "python"] and not job["is_synthetic"]
    assert admin_call(workspace, "job-create", job_fields).status_code == 409
    with get_engine().connect() as owner:
        assert owner.scalar(audit_count, actor) == previous_creates + 1
    assert workspace.personal("bookmarks/save", candidate, bookmark).status_code == 200
    assert workspace.personal("applications/create", candidate, bookmark).status_code == 200
    onnx = os.environ.get("ROLELENS_EMBEDDING_BACKEND") == "onnx" and os.environ.get("ROLELENS_ONNX_ARTIFACTS")
    with get_engine().begin() as owner:
        vector = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
        owner.execute(text("UPDATE jobs SET embedding=CAST(:vector AS vector) WHERE id=:id"),
                      {"vector": str(vector), "id": job["id"]})
    updated = admin_call(workspace, "job-edit", job_fields | job_id | {"title": f"{slug} Backend Engineer"})
    assert updated.status_code == 200, updated.text
    with get_engine().connect() as owner:
        assert owner.scalar(text("SELECT embedding IS NULL FROM jobs WHERE id=:id"), job_id)
    if onnx:
        embedded = admin_call(workspace, "job-embed", job_id)
        assert embedded.status_code == 200, embedded.text
        with get_engine().connect() as owner:
            dimension, norm = owner.execute(text("SELECT vector_dims(embedding), vector_norm(embedding) FROM jobs WHERE id=:id"), job_id).one()
        assert dimension == EMBEDDING_DIMENSION and norm == pytest.approx(1.0)
        found = workspace.personal("recommendations", candidate, {"query": slug}).json()
        assert any(row["job_id"] == job["id"] and row["title"] == updated.json()["title"] for row in found["results"])
        demo = workspace.client.post("/api/demo/recommendations", json={"query": slug}, headers=workspace.demo)
        assert demo.status_code == 200, demo.text
        assert all(row["is_synthetic"] and row["job_id"] != job["id"] for row in demo.json()["results"])
    with workspace.guest_engine.connect() as guest:
        assert guest.scalar(text("SELECT count(*) FROM jobs WHERE id=:id"), job_id) == 0
    page = admin_call(workspace, "jobs", {"search": slug, "active": True, "synthetic": False}).json()
    assert [row["id"] for row in page["items"]] == [job["id"]]
    assert admin_call(workspace, "jobs", {"search": slug, "synthetic": True}).json()["items"] == []
    assert admin_call(workspace, "job-status", job_id | {"is_active": False}).status_code == 200
    assert not workspace.personal("bookmarks/list", candidate, {}).json()["items"][0]["job"]["is_active"]
    assert workspace.personal("applications/list", candidate, {}).json()["items"][0]["job_id"] == job["id"]
    assert admin_call(workspace, "job-status", job_id | {"is_active": True}).status_code == 200
    actions = {event["action"] for event in admin_call(workspace, "audit").json()["items"] if event["job_id"] == job["id"]}
    expected = {"job.create", "job.edit", "job.activate", "job.deactivate"}
    assert actions == (expected | {"job.embed"} if onnx else expected)
    for action, data in (
        ("overview", {}), ("accounts", {}), ("account-status", {"id": candidate["account_id"], "status": "disabled"}),
        ("jobs", {}), ("job-create", job_fields), ("job-edit", job_fields | job_id),
        ("job-status", job_id | {"is_active": False}), ("job-embed", job_id), ("audit", {}),
    ):
        assert admin_call(workspace, action, data, label="a").status_code == 403
        assert admin_call(workspace, action, data, headers=workspace.demo).status_code == 404
    assert workspace.client.post("/api/auth/internal/candidate/assistant/list", headers=workspace.service,
                                 json={"payload": {"session_id": str(workspace.sessions["admin"])}, "data": {}}).status_code == 403
    assert workspace.client.post("/api/auth/internal/candidate/applications/list", headers=workspace.service,
                                 json={"payload": {"session_id": str(workspace.sessions["admin"])}, "data": {}}).status_code == 403


def test_own_account_details_use_restricted_roles_and_the_session_owner(workspace):
    base = "/api/auth/internal/account/details"
    candidate = {"session_id": str(workspace.sessions["a"])}
    other = {"session_id": workspace.register_candidate()["session_id"]}
    admin = {"session_id": str(workspace.sessions["admin"])}
    details = {"first_name": "Renée", "surname": None, "birthdate": None}
    assert workspace.client.post(base, json=candidate, headers=workspace.demo).status_code == 404
    assert workspace.client.post(base, json=candidate | {"account_id": str(workspace.accounts["b"])},
                                 headers=workspace.service).status_code == 422
    assert workspace.client.post(base + "/update", json=candidate | {"details": details, "account_id": str(workspace.accounts["b"])},
                                 headers=workspace.service).status_code == 422
    for session in (candidate, admin):
        assert workspace.client.post(base + "/update", json=session | {"details": details},
                                     headers=workspace.service).status_code == 204
        own = workspace.client.post(base, json=session, headers=workspace.service).json()
        assert own["first_name"] == "Renée" and own["has_details"]
    assert workspace.client.post(base, json=other, headers=workspace.service).json()["first_name"] is None
    for label in ("disabled", "expired"):
        request = {"session_id": str(workspace.sessions[label])}
        assert workspace.client.post(base, json=request, headers=workspace.service).status_code == 401
        assert workspace.client.post(base + "/update", json=request | {"details": details},
                                     headers=workspace.service).status_code == 401
    with account_auth._auth_engine().connect() as db:
        assert not db.scalar(text("SELECT has_table_privilege(current_user, 'public.account_details', 'SELECT')"))
        assert not db.scalar(text("SELECT has_table_privilege(current_user, 'public.account_details', 'UPDATE')"))
    with runtime_engine("rolelens_admin_runtime").connect() as db:
        assert not db.scalar(text("SELECT has_table_privilege(current_user, 'public.account_details', 'SELECT')"))
        assert not db.scalar(text("SELECT has_function_privilege(current_user, "
                                  "'rolelens_private.read_account_details(uuid)', 'EXECUTE')"))


def test_account_erasure_requires_recent_session_and_removes_only_owned_data(workspace):
    subject = f"erasure-{uuid4()}"
    candidate = workspace.register_candidate(subject)
    other = workspace.register_candidate()
    account_id = UUID(candidate["account_id"])
    other_id = UUID(other["account_id"])
    confirmation = {"confirmation": "DELETE MY ACCOUNT"}
    job = {"job_id": str(workspace.job)}
    for account in (candidate, other):
        assert workspace.client.post("/api/auth/internal/account/details/update", headers=workspace.service,
                                     json={"session_id": account["session_id"], "details": {
                                         "first_name": "Fixture", "surname": None, "birthdate": "2000-01-01",
                                     }}).status_code == 204
        assert workspace.personal("profile/update", account, {"candidate_skills": ["Python"]}).status_code == 200
        assert workspace.personal("bookmarks/save", account, job).status_code == 200
        assert workspace.personal("applications/create", account, job).status_code == 200
    profile = workspace.personal("profile", candidate).json()["id"]
    threads = {}
    for owner in (account_id, other_id):
        with owned_checkpoint(owner, uuid4(), create=True) as thread:
            stored = empty_checkpoint()
            stored["channel_values"] = {"messages": [HumanMessage(content="QA checkpoint")], "turn_complete": True}
            stored["channel_versions"] = {"messages": "1", "turn_complete": "1"}
            checkpoint_config = thread.saver.put(thread.config, stored, {}, stored["channel_versions"])
            thread.saver.put_writes(checkpoint_config, [("messages", [AIMessage(content="QA write")])], "qa")
            threads[owner] = thread.config["configurable"]["thread_id"]

    with get_engine().begin() as db:
        audit = db.scalar(text("INSERT INTO admin_audit_events(actor_account_id,target_account_id,action) "
                               "VALUES (:admin,:target,'test.erasure') RETURNING id"),
                          {"admin": workspace.accounts["admin"], "target": account_id})
        db.execute(text("UPDATE auth_sessions SET issued_at=now()-interval '11 minutes' WHERE id=:id"),
                   {"id": candidate["session_id"]})
    assert workspace.personal("account-delete", candidate, confirmation).status_code == 403
    assert workspace.personal("account-delete", candidate, {"confirmation": "wrong"}).status_code == 422
    assert workspace.personal("account-delete", candidate, confirmation | {"account_id": other["account_id"]}).status_code == 422
    assert workspace.client.post("/api/auth/internal/candidate/account-delete", headers=workspace.demo, json={}).status_code == 404
    admin = {"session_id": str(workspace.sessions["admin"])}
    assert workspace.personal("account-delete", admin, confirmation).status_code == 403
    refreshed = workspace.register_candidate(subject)
    with runtime_engine("rolelens_candidate").begin() as db:
        configure_account(db, account_id)
        assert not db.scalar(text("SELECT rolelens_private.erase_candidate(:id)"), {"id": other["session_id"]})
    with pytest.raises(DBAPIError) as denied, runtime_engine("rolelens_candidate").begin() as db:
        configure_account(db, account_id)
        db.execute(text("DELETE FROM public.user_accounts WHERE id=:id"), {"id": account_id})
    assert denied.value.orig.sqlstate == "42501"
    with ThreadPoolExecutor(max_workers=1) as workers:
        with owned_checkpoint(account_id, uuid4(), create=True):
            started = workers.submit(workspace.personal, "account-delete", refreshed, confirmation)
            # The checkpoint transaction holds the same account's share lock.
            with pytest.raises(TimeoutError):
                started.result(timeout=0.15)
        assert started.result(timeout=10).status_code == 204
    for revoked in (candidate, refreshed):
        assert workspace.personal("profile", revoked).status_code == 401
    assert workspace.personal("profile", other).status_code == 200
    with get_engine().connect() as db:
        tables = {"user_accounts": "id", "auth_sessions": "account_id", "user_profiles": "account_id",
                  "saved_jobs": "account_id", "job_applications": "account_id", "conversations": "account_id",
                  "account_details": "account_id"}
        for table, key in tables.items():
            assert db.scalar(text(f"SELECT count(*) FROM {table} WHERE {key}=:id"), {"id": account_id}) == 0
            assert db.scalar(text(f"SELECT count(*) FROM {table} WHERE {key}=:id"), {"id": other_id}) > 0
        assert db.scalar(text("SELECT count(*) FROM preference_events WHERE user_profile_id=:id"), {"id": profile}) == 0
        for table in ("checkpoints", "checkpoint_blobs", "checkpoint_writes"):
            assert db.scalar(text(f"SELECT count(*) FROM rolelens_v2_checkpoints.{table} WHERE thread_id=:id"),
                             {"id": threads[account_id]}) == 0
            assert db.scalar(text(f"SELECT count(*) FROM rolelens_v2_checkpoints.{table} WHERE thread_id=:id"),
                             {"id": threads[other_id]}) > 0
        assert db.execute(text("SELECT actor_account_id,target_account_id FROM admin_audit_events WHERE id=:id"),
                          {"id": audit}).one() == (workspace.accounts["admin"], None)
        assert db.scalar(text("SELECT count(*) FROM jobs WHERE id=:id"), {"id": workspace.job}) == 1
    assert workspace.client.get("/api/demo/profile", headers=workspace.demo).status_code == 200
