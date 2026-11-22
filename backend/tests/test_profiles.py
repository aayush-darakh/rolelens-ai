from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.models import PreferenceEvent
from app.services import profile_service


def test_create_and_retrieve_profile(client: TestClient) -> None:
    response = client.post(
        "/api/profiles",
        json={
            "preferred_roles": [" Backend Engineer ", "Backend Engineer"],
            "candidate_skills": ["SQL", " Python ", "python", "Postgres", "PostgreSQL"],
            "location_preferences": ["Bengaluru"],
            "work_mode_preferences": [" REMOTE ", "on-site", "Remote"],
            "constraints": {
                "employment_types": [" Internship ", "FULL_TIME", "full time"],
                "visa_sponsorship": True,
            },
        },
    )
    assert response.status_code == 201
    profile = response.json()
    assert profile["preferred_roles"] == ["Backend Engineer"]
    assert profile["candidate_skills"] == ["postgresql", "python", "sql"]
    assert profile["work_mode_preferences"] == ["remote", "onsite"]
    assert profile["constraints"] == {
        "employment_types": ["internship", "full-time"],
        "visa_sponsorship": True,
    }
    path = f"/api/profiles/{profile['id']}"
    assert client.get(path).json() == profile
    assert client.get(f"{path}/history").json() == []


def test_partial_updates_preserve_preferences_and_record_history(client: TestClient) -> None:
    original = client.post(
        "/api/profiles",
        json={
            "preferred_roles": ["Python Developer"],
            "candidate_skills": ["Python"],
            "location_preferences": ["Pune"],
            "work_mode_preferences": ["hybrid"],
            "constraints": {"visa_sponsorship": True, "employment_types": ["internship"]},
        },
    ).json()
    path = f"/api/profiles/{original['id']}"
    response = client.patch(
        path,
        json={
            "candidate_skills": ["FastAPI", "Python"],
            "constraints": {"employment_types": ["full time", "contract"]},
        },
    )
    assert response.status_code == 200
    changed = response.json()
    for field in ("preferred_roles", "location_preferences", "work_mode_preferences"):
        assert changed[field] == original[field]
    assert changed["candidate_skills"] == ["fastapi", "python"]
    assert changed["constraints"] == {
        "visa_sponsorship": True,
        "employment_types": ["full-time", "contract"],
    }

    events = client.get(f"{path}/history").json()
    assert len(events) == 2
    by_field = {event["changed_field"]: event for event in events}
    assert by_field["candidate_skills"]["previous_value"] == ["python"]
    assert by_field["candidate_skills"]["new_value"] == ["fastapi", "python"]
    assert by_field["constraints"]["previous_value"] == original["constraints"]
    assert by_field["constraints"]["new_value"] == changed["constraints"]
    assert all(event["user_profile_id"] == original["id"] for event in events)

    no_op = client.patch(
        path,
        json={
            "candidate_skills": [" PYTHON ", "FASTAPI", "python"],
            "constraints": {"employment_types": ["full_time", "contract"]},
        },
    )
    assert no_op.json() == changed
    assert client.patch(path, json={}).json() == changed
    assert client.get(f"{path}/history").json() == events

    response = client.patch(path, json={"constraints": {"visa_sponsorship": 1}})
    assert response.json()["constraints"]["visa_sponsorship"] == 1
    assert type(client.get(path).json()["constraints"]["visa_sponsorship"]) is int
    history = client.get(f"{path}/history").json()
    assert history[:2] == events
    assert history[2]["previous_value"]["visa_sponsorship"] is True
    assert type(history[2]["new_value"]["visa_sponsorship"]) is int
    assert history[2]["changed_at"] > history[1]["changed_at"]


def test_profile_update_rolls_back_when_history_insert_fails(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = client.post("/api/profiles", json={"preferred_roles": ["Backend Engineer"]}).json()
    path = f"/api/profiles/{profile['id']}"

    def orphan_event(**values: object) -> PreferenceEvent:
        return PreferenceEvent(**(values | {"user_profile_id": uuid4()}))

    with monkeypatch.context() as patch:
        patch.setattr(profile_service, "PreferenceEvent", orphan_event)
        with pytest.raises(IntegrityError) as failure:
            client.patch(path, json={"preferred_roles": ["Frontend Engineer"]})
    assert failure.value.orig.sqlstate == "23503"
    assert client.get(path).json() == profile
    assert client.get(f"{path}/history").json() == []


@pytest.mark.parametrize(
    "payload",
    [
        {"candidate_skills": ["  "]},
        {"candidate_skills": None},
        {"work_mode_preferences": ["part-time"]},
        {"constraints": {"employment_types": ["casual"]}},
        {"constraints": {"nested": {"name": "bad\x00value"}}},
        {"id": str(uuid4())},
    ],
)
def test_invalid_profile_inputs_return_422(client: TestClient, payload: dict[str, object]) -> None:
    assert client.post("/api/profiles", json=payload).status_code == 422


@pytest.mark.parametrize(
    "body",
    [b'{"constraints":{"limit":1e400}}', b'{"constraints":{"label":"\\ud800"}}'],
)
def test_invalid_constraint_json_returns_serializable_422(client: TestClient, body: bytes) -> None:
    response = client.post(
        "/api/profiles", content=body, headers={"content-type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][:2] == ["body", "constraints"]


def test_profile_uuid_and_missing_profile_statuses(client: TestClient) -> None:
    assert client.get("/api/profiles/invalid-uuid").status_code == 422
    missing = f"/api/profiles/{uuid4()}"
    assert client.get(missing).status_code == 404
    assert client.patch(missing, json={"candidate_skills": ["Python"]}).status_code == 404
    assert client.get(f"{missing}/history").status_code == 404
