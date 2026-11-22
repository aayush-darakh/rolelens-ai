from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.schemas.search import (
    HybridJobResult,
    HybridSearchResponse,
    LexicalJobResult,
    SearchJobMetadata,
    SearchRequest,
)
from app.schemas.semantic import SemanticJobResult
from app.search.lexical import lexical_candidates
from app.search.semantic import semantic_candidates

DEFAULT_CANDIDATE_LIMIT = 40
RRF_K = 60


def _rank_by_id[Result: SearchJobMetadata](
    results: Sequence[Result],
) -> dict[UUID, tuple[int, Result]]:
    positions = {}
    for rank, result in enumerate(results, start=1):
        positions.setdefault(result.job_id, (rank, result))
    return positions


def fuse_rankings(
    keyword_results: Sequence[LexicalJobResult],
    semantic_results: Sequence[SemanticJobResult],
    *,
    limit: int,
    k: int = RRF_K,
) -> list[HybridJobResult]:
    """Fuse the supplied rankings in their given order, independently of raw scores."""
    if limit < 1 or k < 1:
        raise ValueError("Result limit and RRF k must be positive")

    keyword = _rank_by_id(keyword_results)
    semantic = _rank_by_id(semantic_results)
    scores = {job_id: 1 / (k + rank) for job_id, (rank, _) in keyword.items()}
    for job_id, (rank, _) in semantic.items():
        scores[job_id] = scores.get(job_id, 0.0) + 1 / (k + rank)

    ordered = sorted(scores, key=lambda job_id: (-scores[job_id], job_id))
    metadata_fields = set(SearchJobMetadata.model_fields)
    results = []
    for rank, job_id in enumerate(ordered[:limit], start=1):
        keyword_rank, keyword_hit = keyword.get(job_id, (None, None))
        semantic_rank, semantic_hit = semantic.get(job_id, (None, None))
        metadata = keyword_hit if keyword_hit is not None else semantic_hit
        assert metadata is not None
        results.append(
            HybridJobResult(
                **metadata.model_dump(include=metadata_fields),
                rank=rank,
                rrf_score=scores[job_id],
                semantic_rank=semantic_rank,
                keyword_rank=keyword_rank,
                semantic_similarity=semantic_hit.similarity_score if semantic_hit else None,
                keyword_score=keyword_hit.keyword_score if keyword_hit else None,
            )
        )
    return results


def retrieve_candidates(
    db: Session,
    query: str,
    *,
    candidate_limit: int = DEFAULT_CANDIDATE_LIMIT,
    conditions: Sequence[ColumnElement[bool]] = (),
) -> tuple[list[LexicalJobResult], list[SemanticJobResult]]:
    if candidate_limit < 1:
        raise ValueError("Candidate limit must be positive")
    # Encode before the first query opens a database transaction.
    scope = {"conditions": conditions} if conditions else {}
    semantic = semantic_candidates(db, query, limit=candidate_limit, **scope)
    keyword = lexical_candidates(db, query, limit=candidate_limit, **scope)
    return keyword, semantic


def search_hybrid(
    db: Session, request: SearchRequest, *, candidate_limit: int = DEFAULT_CANDIDATE_LIMIT
) -> HybridSearchResponse:
    if candidate_limit < request.limit:
        raise ValueError("Candidate limit must cover the requested result count")
    keyword, semantic = retrieve_candidates(db, request.query, candidate_limit=candidate_limit)
    results = fuse_rankings(keyword, semantic, limit=request.limit)
    return HybridSearchResponse(query=request.query, results=results, total_returned=len(results))
