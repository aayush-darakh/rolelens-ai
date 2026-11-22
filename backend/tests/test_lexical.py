from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE, SyntheticJobRecord
from app.services.job_service import upsert_job

SEARCH_PATH = "/api/jobs/search/lexical"
pytestmark = pytest.mark.usefixtures("isolated_jobs")


def test_keyword_weights_and_active_filter(client: TestClient, db_session: Session) -> None:
    fields = {
        1: {"description": "FastAPI"},
        2: {"preferred_skills": ["fastapi"]},
        3: {"required_skills": ["fastapi"]},
        4: {"title": "FastAPI Engineer"},
        5: {"title": "FastAPI Engineer", "is_active": False},
    }
    with db_session.begin():
        for number, overrides in fields.items():
            defaults = {"title": "Engineer", "description": "Technical role."}
            db_session.add(
                Job(
                    id=UUID(int=number),
                    source=SYNTHETIC_SOURCE,
                    source_job_id=str(number),
                    company="Fictional Company",
                    **(defaults | overrides),
                )
            )

    response = client.post(SEARCH_PATH, json={"query": " FastAPI "})
    assert response.status_code == 200
    payload = response.json()
    assert payload["query"] == "FastAPI" and payload["total_returned"] == 4
    results = payload["results"]
    assert [job["job_id"] for job in results] == [
        str(UUID(int=number)) for number in (4, 3, 2, 1)
    ]
    assert [job["rank"] for job in results] == [1, 2, 3, 4]
    scores = [job["keyword_score"] for job in results]
    assert all(a > b > 0 for a, b in zip(scores, scores[1:]))
    assert all(job["location"] is None and job["is_synthetic"] for job in results)


@pytest.mark.parametrize(
    "query",
    [
        "I am looking for FastAPI alongside completelyunmatchedterm",
        "missingterm | !(FastAPI) & \"'\\",
        "FastAPI",
    ],
)
def test_keyword_queries_match_partial_terms_safely(
    client: TestClient, db_session: Session, query: str
) -> None:
    with db_session.begin():
        for number, skill in [(2, "fastapi"), (1, "fastapi"), (3, "react")]:
            db_session.add(
                Job(
                    id=UUID(int=number),
                    source=SYNTHETIC_SOURCE,
                    source_job_id=str(number),
                    title="Engineer",
                    company="Fictional Company",
                    description="Technical role.",
                    required_skills=[skill],
                )
            )
    response = client.post(SEARCH_PATH, json={"query": query, "limit": 1})
    assert response.status_code == 200
    assert response.json()["total_returned"] == 1
    assert response.json()["results"][0]["job_id"] == str(UUID(int=1))


@pytest.mark.parametrize("query", ["the and of to", "| & ! ' ()"])
def test_keyword_search_without_lexemes_returns_empty(client: TestClient, query: str) -> None:
    response = client.post(SEARCH_PATH, json={"query": query})
    assert response.status_code == 200
    assert response.json() == {"query": query, "results": [], "total_returned": 0}


def test_search_vector_tracks_ingestion_updates(client: TestClient, db_session: Session) -> None:
    record = SyntheticJobRecord(
        source=SYNTHETIC_SOURCE,
        source_job_id="index-sync",
        category="ai-ml",
        is_synthetic=True,
        title="Engineer",
        company="Fictional Company",
        description="Technical role.",
        required_skills=["React"],
        preferred_skills=["Docker"],
        is_active=True,
    )
    with db_session.begin():
        assert upsert_job(db_session, record) == "inserted"
    original = client.post(SEARCH_PATH, json={"query": "React"}).json()["results"][0]
    with db_session.begin():
        updated = SyntheticJobRecord.model_validate(
            record.model_dump()
            | {"required_skills": ["LangGraph", "RAG", "LLM"], "preferred_skills": ["PostgreSQL"]}
        )
        assert upsert_job(db_session, updated) == "updated"
    for query in ("React", "Docker"):
        assert client.post(SEARCH_PATH, json={"query": query}).json()["results"] == []
    for query in ("LangGraph", "RAG", "LLM", "PostgreSQL"):
        result = client.post(SEARCH_PATH, json={"query": query}).json()["results"][0]
        assert result["job_id"] == original["job_id"]
    with db_session.begin():
        assert upsert_job(db_session, updated.model_copy(update={"is_active": False})) == "updated"
    assert client.post(SEARCH_PATH, json={"query": "LangGraph"}).json()["results"] == []
