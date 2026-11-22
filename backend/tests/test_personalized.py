from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.core.config import EMBEDDING_DIMENSION
from app.models import Job, UserProfile
from app.schemas.job import SYNTHETIC_SOURCE
from app.search import semantic
from app.search.embeddings import ModelUnavailable
from app.search.hybrid import retrieve_candidates
from app.services import personalized_service

PATH = "/api/jobs/search/personalized"
VECTOR = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)
pytestmark = pytest.mark.usefixtures("isolated_jobs")


@pytest.fixture
def model(monkeypatch: pytest.MonkeyPatch) -> Mock:
    encoder = Mock(return_value=VECTOR)
    monkeypatch.setattr(semantic, "encode_search_query", encoder)
    return encoder


def seed(db: Session, *jobs: dict) -> None:
    with db.begin():
        for number, overrides in enumerate(jobs, start=1):
            columns = {
                "title": "Python Software Engineer",
                "company": "Fictional Company",
                "description": "Build Python APIs.",
                "embedding": VECTOR,
                "work_mode": "onsite",
                "location": "Bengaluru, India",
                "employment_type": "internship",
            }
            db.add(Job(
                id=UUID(int=number), source=SYNTHETIC_SOURCE, source_job_id=str(number),
                **(columns | overrides),
            ))


def create_profile(client: TestClient, hard: dict | None = None, **fields) -> dict:
    constraints = fields.pop("constraints", {})
    if hard is not None:
        constraints = constraints | {"hard_constraints": hard}
    response = client.post("/api/profiles", json=fields | {"constraints": constraints})
    assert response.status_code == 201, response.json()
    return response.json()


def search(client: TestClient, profile: dict, *, query: str = "Python internship", **fields) -> dict:
    response = client.post(PATH, json={"profile_id": profile["id"], "query": query, **fields})
    assert response.status_code == 200, response.json()
    return response.json()


def test_a_internships_only_and_backend_coverage(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(
        db_session,
        {"title": "Python Backend Intern", "required_skills": ["python", "postgresql", "fastapi"],
         "preferred_skills": ["Docker"]},
        {"employment_type": "full-time"},
        {"employment_type": "contract"},
        {"employment_type": None},
    )
    profile = create_profile(
        client, {"employment_types": ["INTERNSHIP"]}, preferred_roles=["Python Backend Developer"],
        candidate_skills=["Python", "Postgres", "Docker"], constraints={"employment_types": ["contract"]},
    )
    result = search(client, profile, include_exclusions=True)
    assert result["query"] == "Python internship"
    model.assert_called_once_with("Python internship\nPython Backend Developer")
    assert result["total_returned"] == 1
    job = result["results"][0]
    assert job["employment_type"] == "internship"
    assert job["score_breakdown"]["required_skill_coverage"] == pytest.approx(2 / 3)
    assert job["score_breakdown"]["preferred_skill_coverage"] == 1
    assert job["explanation"]["matched_required_skills"] == ["postgresql", "python"]
    assert job["explanation"]["required_skills_not_listed"] == ["fastapi"]
    assert job["explanation"]["matched_preferred_skills"] == ["docker"]
    assert job["explanation"]["preferred_role_alignment"]["score"] == 1
    assert [row["reasons"][0]["code"] for row in result["exclusions"]] == [
        "employment_type_not_allowed", "employment_type_not_allowed", "employment_type_unknown",
    ]
    assert search(client, profile)["exclusions"] == []


@pytest.mark.parametrize(
    ("policy", "expected"),
    [(["remote"], [1]), (["on-site"], [2]), (["hybrid"], [3]), ([], [1, 2, 3, 4])],
)
def test_b_work_modes_and_unknown_metadata(
    client: TestClient, db_session: Session, model: Mock, policy: list[str], expected: list[int]
) -> None:
    seed(
        db_session,
        {"work_mode": "remote"},
        {"work_mode": "onsite"},
        {"work_mode": "hybrid"},
        {"work_mode": None},
        {"work_mode": "remote", "is_active": False},
    )
    profile = create_profile(client, {"work_modes": policy}, work_mode_preferences=["hybrid"])
    result = search(client, profile, include_exclusions=True)
    assert [UUID(job["job_id"]).int for job in result["results"]] == expected
    audit = {UUID(row["job_id"]).int: row for row in result["exclusions"]}
    assert audit[5]["reasons"][0]["code"] == "inactive_job"
    if policy:
        assert audit[4]["reasons"][0]["code"] == "work_mode_unknown"


@pytest.mark.parametrize(("location", "allowed"), [("Bengaluru", [1, 2, 6]), ("Bengaluru, India", [1, 2])])
def test_c_remote_or_exact_onsite_location(
    client: TestClient, db_session: Session, model: Mock, location: str, allowed: list[int]
) -> None:
    seed(
        db_session,
        {"work_mode": "remote", "location": None},
        {"location": "  BENGALURU  ,  India "},
        {"location": "Bengaluru East, India"},
        {"location": None},
        {"work_mode": None},
        {"location": "Bengaluru, Elsewhere"},
        {"location": "Pune, India"},
    )
    profile = create_profile(client, {"work_modes": ["remote", "on-site"], "locations": [location]})
    result = search(client, profile, include_exclusions=True)
    assert [UUID(job["job_id"]).int for job in result["results"]] == allowed
    assert result["evaluated_constraints"] == ["active", "work_mode", "location"]
    remote_location = result["results"][0]["explanation"]["satisfied_hard_constraints"][-1]
    assert remote_location["constraint"] == "location" and "exception" in remote_location["message"]
    audit = {UUID(row["job_id"]).int: row for row in result["exclusions"]}
    assert audit[3]["reasons"][0]["code"] == "location_not_allowed"
    assert audit[4]["reasons"][0]["code"] == "location_unknown"
    assert audit[5]["reasons"][0]["code"] == "work_mode_unknown"


def test_location_only_applies_to_remote_and_missing_modes(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(db_session, {"work_mode": "remote", "location": "Pune"}, {"work_mode": None})
    profile = create_profile(client, {"locations": ["Bengaluru"]})
    result = search(client, profile)
    assert result["results"][0]["work_mode"] is None and result["total_returned"] == 1


def test_location_allowlist_combines_city_and_full_label(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(
        db_session,
        {},
        {"location": "Pune, India"},
        {"location": "Bengaluru, Elsewhere"},
        {"location": "Pune East, India"},
    )
    profile = create_profile(client, {"locations": ["Bengaluru, India", "Pune"]})
    assert [UUID(job["job_id"]).int for job in search(client, profile)["results"]] == [1, 2]


def test_d_identical_constraints_different_skills_change_order(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(db_session, {"required_skills": ["Python"]}, {"required_skills": ["React"]})
    hard = {"employment_types": ["internship"]}
    python = create_profile(client, hard, candidate_skills=["Python"])
    react = create_profile(client, hard, candidate_skills=["React.js"])
    python_result = search(client, python)["results"]
    react_result = search(client, react)["results"]
    assert [UUID(job["job_id"]).int for job in python_result] == [1, 2]
    assert [UUID(job["job_id"]).int for job in react_result] == [2, 1]
    assert python_result[0]["explanation"]["matched_required_skills"] == ["python"]
    assert react_result[0]["explanation"]["matched_required_skills"] == ["react"]
    assert react_result[0]["retrieval_rank"] == 2
    assert search(client, react)["results"] == react_result


def test_e_patch_merges_hard_fields_persists_history_and_rejects_conflicts(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(db_session, {}, {"work_mode": "remote", "location": "Pune"}, {"employment_type": "contract"})
    policy = {"work_modes": ["onsite"], "locations": ["Bengaluru"], "employment_types": ["internship"]}
    profile = create_profile(
        client, policy, candidate_skills=["Python"], preferred_roles=["Backend Engineer"],
        location_preferences=["Pune"], constraints={"visa_sponsorship": True},
    )
    url = f"/api/profiles/{profile['id']}"
    assert search(client, profile)["total_returned"] == 1
    conflict = client.patch(url, json={"constraints": {"hard_constraints": {"work_modes": ["remote"]}}})
    assert conflict.status_code == 422
    assert client.get(url).json() == profile and client.get(f"{url}/history").json() == []

    updated = client.patch(
        url, json={"constraints": {"hard_constraints": {"work_modes": ["remote", "onsite"]}}}
    )
    assert updated.status_code == 200
    saved = client.get(url).json()
    assert saved["candidate_skills"] == ["python"]
    assert saved["preferred_roles"] == ["Backend Engineer"] and saved["location_preferences"] == ["Pune"]
    assert saved["constraints"] == {
        "visa_sponsorship": True,
        "hard_constraints": policy | {"work_modes": ["remote", "onsite"]},
    }
    assert search(client, profile)["total_returned"] == 2
    history = client.get(f"{url}/history").json()
    assert len(history) == 1 and history[0]["changed_field"] == "constraints"
    assert history[0]["previous_value"] == profile["constraints"]
    assert history[0]["new_value"] == saved["constraints"]


def test_f_empty_eligibility_skips_model_and_audit_is_bounded(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(db_session, *[{} for _ in range(8)])
    profile = create_profile(client, {"locations": ["Unavailable City"]})
    empty = search(client, profile)
    assert empty["total_returned"] == 0 and empty["results"] == empty["exclusions"] == []
    audit = search(client, profile, include_exclusions=True)
    assert audit["total_returned"] == 0 and len(audit["exclusions"]) == 5
    assert all(row["eligible"] is False for row in audit["exclusions"])
    assert [UUID(row["job_id"]).int for row in audit["exclusions"]] == list(range(1, 6))
    assert all(row["reasons"][0]["code"] == "location_not_allowed" for row in audit["exclusions"])
    model.assert_not_called()


def test_hard_filter_runs_before_both_candidate_limits(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    seed(db_session, *[{} for _ in range(41)], {"work_mode": "remote"})
    eligible = UUID(int=42)
    with db_session.begin():
        keyword_hits, semantic_hits = retrieve_candidates(db_session, "Python")
    assert len(keyword_hits) == len(semantic_hits) == 40
    assert all(job.job_id != eligible for job in keyword_hits + semantic_hits)
    profile = create_profile(client, {"work_modes": ["remote"]})
    results = search(client, profile, query="Python")["results"]
    assert len(results) == 1 and results[0]["job_id"] == str(eligible)
    assert (results[0]["keyword_rank"], results[0]["semantic_rank"]) == (1, 1)


@pytest.mark.parametrize(
    "fields", [{"profile_id": "not-a-uuid"}, {"query": " "}, {"limit": 21}, {"include_exclusions": "true"}]
)
def test_invalid_requests_return_422(client: TestClient, fields: dict) -> None:
    assert client.post(PATH, json={"profile_id": str(uuid4()), "query": "Python"} | fields).status_code == 422


def test_missing_profile_returns_404_and_bad_saved_policy_fails_closed(
    client: TestClient, db_session: Session, model: Mock
) -> None:
    assert client.post(PATH, json={"profile_id": str(uuid4()), "query": "Python"}).status_code == 404
    with db_session.begin():
        profile = UserProfile(constraints={"hard_constraints": {"work_modes": ["bad-mode"]}})
        db_session.add(profile)
        db_session.flush()
        profile_id = str(profile.id)
    assert client.post(PATH, json={"profile_id": profile_id, "query": "Python"}).status_code == 422
    model.assert_not_called()


def test_conflicting_hard_policy_rejected_on_create(client: TestClient) -> None:
    payload = {"constraints": {"hard_constraints": {"work_modes": ["remote"], "locations": ["Pune"]}}}
    assert client.post("/api/profiles", json=payload).status_code == 422


@pytest.mark.parametrize(
    ("error", "detail"),
    [(ModelUnavailable("secret"), "Embedding service unavailable"),
     (OperationalError(None, None, OSError("secret")), "Database unavailable")],
)
def test_personalized_failures_are_sanitized(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception, detail: str
) -> None:
    monkeypatch.setattr(personalized_service, "search_personalized", Mock(side_effect=error))
    response = client.post(PATH, json={"profile_id": str(uuid4()), "query": "Python"})
    assert response.status_code == 503 and response.json() == {"detail": detail}
