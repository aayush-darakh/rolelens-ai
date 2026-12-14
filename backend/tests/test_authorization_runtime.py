"""Run with ROLELENS_TEST_RBAC=1 against the disposable rolelens-v2-rbac-qa service."""

import os
import secrets
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from psycopg import sql
from sqlalchemy import create_engine, delete, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.agent.config import AgentSettings
from app.api import account_auth, public_demo
from app.core.config import EMBEDDING_DIMENSION
from app.core.config import get_settings
from app.db.ownership import owned_checkpoint, runtime_engine
from app.db.session import get_db, get_engine
from app.main import create_app
from app.models import Job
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

    def register_candidate(self):
        response = self.client.post("/api/auth/internal/register", headers=self.service,
                                    json={"issuer": "https://accounts.google.com", "subject": f"qa-{uuid4()}"})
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
