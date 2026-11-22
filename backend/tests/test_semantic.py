from unittest.mock import Mock
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api import jobs as jobs_api
from app.core.config import EMBEDDING_DIMENSION
from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE
from app.search import semantic
from app.search.embeddings import ModelUnavailable

SEARCH_PATH = "/api/jobs/search/semantic"


def vector(first: float, second: float = 0.0) -> list[float]:
    return [first, second] + [0.0] * (EMBEDDING_DIMENSION - 2)


@pytest.mark.usefixtures("isolated_jobs")
def test_semantic_search_ranks_and_filters_in_postgresql(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    encode = Mock(return_value=vector(1.0))
    monkeypatch.setattr(semantic, "encode_search_query", encode)
    with db_session.begin():
        for number, score_vector, active in [
            (6, vector(-1.0), True),
            (5, vector(1.0), False),
            (4, None, True),
            (3, vector(0.6, 0.8), True),
            (2, vector(1.0), True),
            (1, vector(1.0), True),
            (7, vector(0.0), True),
        ]:
            db_session.add(
                Job(
                    id=UUID(int=number),
                    source=SYNTHETIC_SOURCE,
                    source_job_id=str(number),
                    title=f"Job {number}",
                    company="Fictional Company",
                    description="Help build backend APIs.",
                    embedding=score_vector,
                    is_active=active,
                )
            )

    response = client.post(SEARCH_PATH, json={"query": "  Python APIs  "})
    assert response.status_code == 200
    payload = response.json()
    assert payload["query"] == "Python APIs" and payload["total_returned"] == 4
    assert [job["job_id"] for job in payload["results"]] == [
        str(UUID(int=number)) for number in (1, 2, 3, 6)
    ]
    assert [job["similarity_score"] for job in payload["results"]] == pytest.approx(
        [1.0, 1.0, 0.6, -1.0]
    )
    assert all(job["is_synthetic"] and job["location"] is None for job in payload["results"])
    encode.assert_called_once_with("Python APIs")
    limited = client.post(SEARCH_PATH, json={"query": "Python", "limit": 2}).json()
    assert limited["total_returned"] == 2


@pytest.mark.usefixtures("isolated_jobs")
def test_semantic_search_can_return_empty_results(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(semantic, "encode_search_query", Mock(return_value=vector(1.0)))
    assert client.post(SEARCH_PATH, json={"query": "Python"}).json() == {
        "query": "Python",
        "results": [],
        "total_returned": 0,
    }


@pytest.mark.parametrize(
    "payload",
    [
        {"query": ""},
        {"query": "   "},
        {"query": "x" * 501},
        {"query": "Python", "limit": 0},
        {"query": "Python", "limit": 21},
        {"query": "Python", "limit": True},
    ],
)
def test_semantic_search_validates_request(client: TestClient, payload: dict[str, object]) -> None:
    assert client.post(SEARCH_PATH, json=payload).status_code == 422


@pytest.mark.parametrize(
    ("error", "detail"),
    [
        (ModelUnavailable("Internal details"), "Embedding service unavailable"),
        (OperationalError(None, None, OSError("Internal details")), "Database unavailable"),
    ],
)
def test_semantic_search_sanitizes_service_failures(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, error: Exception, detail: str
) -> None:
    monkeypatch.setattr(jobs_api, "search_jobs", Mock(side_effect=error))
    response = client.post(SEARCH_PATH, json={"query": "Python"})
    assert response.status_code == 503 and response.json() == {"detail": detail}
