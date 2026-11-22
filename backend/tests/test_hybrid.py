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
from app.schemas.search import LexicalJobResult, SearchRequest
from app.schemas.semantic import SemanticJobResult
from app.search import hybrid, semantic
from app.search.embeddings import ModelUnavailable

HYBRID_PATH = "/api/jobs/search/hybrid"
LEXICAL_PATH = "/api/jobs/search/lexical"
SEMANTIC_PATH = "/api/jobs/search/semantic"
FIRST_VECTOR = [1.0] + [0.0] * (EMBEDDING_DIMENSION - 1)


def metadata(number: int) -> dict[str, object]:
    return {
        "job_id": UUID(int=number),
        "title": f"Job {number}",
        "company": "Fictional Company",
        "location": None,
        "work_mode": None,
        "employment_type": None,
        "is_synthetic": True,
    }


def test_rrf_merges_by_id_and_preserves_scores_and_ranks() -> None:
    keyword = [
        LexicalJobResult(**metadata(3), keyword_score=1.1, rank=1),
        LexicalJobResult(**metadata(2), keyword_score=0.1, rank=2),
        LexicalJobResult(**metadata(2), keyword_score=0.01, rank=3),
    ]
    semantic_results = [
        SemanticJobResult(**metadata(2), similarity_score=0.9),
        SemanticJobResult(**metadata(1), similarity_score=0.8),
    ]
    fused = hybrid.fuse_rankings(keyword, semantic_results, limit=3)
    assert [hit.job_id.int for hit in fused] == [2, 3, 1]
    assert [hit.rank for hit in fused] == [1, 2, 3]
    assert [hit.rrf_score for hit in fused] == pytest.approx([1 / 62 + 1 / 61, 1 / 61, 1 / 62])
    both, keyword_only, semantic_only = fused
    assert (both.keyword_rank, both.keyword_score, both.semantic_rank, both.semantic_similarity) == (
        2, 0.1, 1, 0.9
    )
    assert keyword_only.semantic_rank is None and keyword_only.semantic_similarity is None
    assert semantic_only.keyword_rank is None and semantic_only.keyword_score is None


def test_rrf_ties_use_uuid_and_limit_applies_after_fusion() -> None:
    keyword = [LexicalJobResult(**metadata(2), keyword_score=700, rank=1)]
    semantic_results = [SemanticJobResult(**metadata(1), similarity_score=-0.5)]
    fused = hybrid.fuse_rankings(keyword, semantic_results, limit=1, k=2)
    assert len(fused) == 1 and fused[0].job_id == UUID(int=1)
    assert fused[0].rrf_score == pytest.approx(1 / 3)
    assert hybrid.fuse_rankings([], [], limit=5) == []


@pytest.mark.parametrize("candidate_limit", [40, 60])
def test_candidate_pool_is_shared_by_both_channels(
    monkeypatch: pytest.MonkeyPatch, candidate_limit: int
) -> None:
    keyword = Mock(return_value=[])
    semantic_search = Mock(return_value=[])
    monkeypatch.setattr(hybrid, "lexical_candidates", keyword)
    monkeypatch.setattr(hybrid, "semantic_candidates", semantic_search)
    db = Mock(spec=Session)
    request = SearchRequest(query="Python")
    kwargs = {"candidate_limit": candidate_limit} if candidate_limit != 40 else {}
    response = hybrid.search_hybrid(db, request, **kwargs)
    assert response.total_returned == 0
    keyword.assert_called_once_with(db, "Python", limit=candidate_limit)
    semantic_search.assert_called_once_with(db, "Python", limit=candidate_limit)


@pytest.mark.usefixtures("isolated_jobs")
def test_hybrid_endpoint_merges_channels_and_semantic_remains_compatible(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(semantic, "encode_search_query", Mock(return_value=FIRST_VECTOR))
    partial_vector = [0.8, 0.6] + [0.0] * (EMBEDDING_DIMENSION - 2)
    with db_session.begin():
        for number, title, embedding, active in [
            (1, "FastAPI Engineer", partial_vector, True),
            (2, "Infrastructure Engineer", FIRST_VECTOR, True),
            (3, "FastAPI Engineer", None, True),
            (4, "FastAPI Engineer", FIRST_VECTOR, False),
        ]:
            db_session.add(
                Job(
                    id=UUID(int=number),
                    source=SYNTHETIC_SOURCE,
                    source_job_id=str(number),
                    title=title,
                    company="Fictional Company",
                    description="Technical role.",
                    is_active=active,
                    embedding=embedding,
                )
            )

    response = client.post(HYBRID_PATH, json={"query": " FastAPI ", "limit": 3})
    assert response.status_code == 200
    payload = response.json()
    assert payload["query"] == "FastAPI" and payload["total_returned"] == 3
    both, semantic_only, keyword_only = payload["results"]
    assert [hit["job_id"] for hit in payload["results"]] == [
        str(UUID(int=number)) for number in (1, 2, 3)
    ]
    assert both["rrf_score"] == pytest.approx(1 / 61 + 1 / 62)
    assert (both["keyword_rank"], both["semantic_rank"]) == (1, 2)
    assert both["semantic_similarity"] == pytest.approx(0.8)
    assert both["keyword_score"] > 0
    assert semantic_only["keyword_rank"] is None and semantic_only["keyword_score"] is None
    assert keyword_only["semantic_rank"] is None and keyword_only["semantic_similarity"] is None

    response = client.post(SEMANTIC_PATH, json={"query": "FastAPI", "limit": 1})
    assert response.status_code == 200
    result = response.json()["results"][0]
    assert result == {**metadata(2), "job_id": str(UUID(int=2)), "title": "Infrastructure Engineer",
                      "similarity_score": 1.0}


@pytest.mark.usefixtures("isolated_jobs")
def test_hybrid_endpoint_returns_empty_when_both_channels_empty(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(semantic, "encode_search_query", Mock(return_value=FIRST_VECTOR))
    response = client.post(HYBRID_PATH, json={"query": "Python"})
    assert response.status_code == 200
    assert response.json() == {"query": "Python", "results": [], "total_returned": 0}


@pytest.mark.parametrize("path", [LEXICAL_PATH, HYBRID_PATH])
@pytest.mark.parametrize(
    "payload",
    [
        {"query": " "},
        {"query": "x" * 501},
        {"query": "React", "limit": 0},
        {"query": "React", "limit": 21},
        {"query": "React", "limit": True},
    ],
)
def test_search_endpoints_validate_input(
    client: TestClient, path: str, payload: dict[str, object]
) -> None:
    assert client.post(path, json=payload).status_code == 422


@pytest.mark.parametrize(
    ("path", "function", "error", "detail"),
    [
        (LEXICAL_PATH, "search_lexical", OperationalError(None, None, OSError()), "Database unavailable"),
        (HYBRID_PATH, "search_hybrid", OperationalError(None, None, OSError()), "Database unavailable"),
        (HYBRID_PATH, "search_hybrid", ModelUnavailable("Internal details"), "Embedding service unavailable"),
    ],
)
def test_search_endpoint_errors_are_sanitized(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    function: str,
    error: Exception,
    detail: str,
) -> None:
    monkeypatch.setattr(jobs_api, function, Mock(side_effect=error))
    response = client.post(path, json={"query": "Python"})
    assert response.status_code == 503 and response.json() == {"detail": detail}
