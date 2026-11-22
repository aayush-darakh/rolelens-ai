from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE


def test_job_pagination_and_filters(client: TestClient, db_session: Session) -> None:
    location = f"Test district {uuid4()}"
    now = datetime.now(UTC)
    fixtures = [
        Job(
            id=uuid4(),
            source=SYNTHETIC_SOURCE,
            source_job_id=f"job-list-test-{uuid4()}",
            title=f"Test Job {position}",
            company="Bramblevane Labs",
            description="Test listing.",
            location=location.upper(),
            is_active=active,
            work_mode=work_mode,
            employment_type=employment_type,
            created_at=now - timedelta(seconds=position),
        )
        for position, (active, work_mode, employment_type) in enumerate(
            [(True, "remote", "full-time"), (False, "hybrid", "contract"), (True, "onsite", None)]
        )
    ]
    ids = [str(job.id) for job in fixtures]
    with db_session.begin():
        db_session.add_all(fixtures)

    params = {"location": location.lower(), "page_size": 2}
    response = client.get("/api/jobs", params=params)
    assert response.status_code == 200
    first = response.json()
    assert (first["page"], first["page_size"], first["total"]) == (1, 2, 3)
    assert [job["id"] for job in first["items"]] == ids[:2]
    assert all(job["is_synthetic"] for job in first["items"])
    second = client.get("/api/jobs", params=params | {"page": 2}).json()
    assert [job["id"] for job in second["items"]] == ids[2:]
    assert second["items"][0]["employment_type"] is None
    assert client.get("/api/jobs", params=params | {"page": 3}).json()["items"] == []

    for filters, expected in [
        ({"active": "false"}, [ids[1]]),
        ({"work_mode": "on-site"}, [ids[2]]),
        ({"employment_type": "FULL_TIME"}, [ids[0]]),
        ({"active": "true", "employment_type": "contract"}, []),
        ({"location": f"%{location}"}, []),
    ]:
        page = client.get("/api/jobs", params=params | filters).json()
        assert [job["id"] for job in page["items"]] == expected
        assert page["total"] == len(expected)


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page_size": 101},
        {"active": "maybe"},
        {"employment_type": "casual"},
        {"work_mode": "office"},
    ],
)
def test_invalid_job_filters_return_422(client: TestClient, params: dict[str, object]) -> None:
    assert client.get("/api/jobs", params=params).status_code == 422
