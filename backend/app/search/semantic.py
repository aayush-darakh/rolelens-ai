from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE
from app.schemas.semantic import SemanticJobResult, SemanticSearchRequest, SemanticSearchResponse
from app.search.embeddings import encode_search_query


def semantic_candidates(
    db: Session, query: str, *, limit: int, conditions: Sequence[ColumnElement[bool]] = ()
) -> list[SemanticJobResult]:
    query_vector = encode_search_query(query)
    distance = Job.embedding.cosine_distance(query_vector)
    rows = db.execute(
        select(
            Job.id.label("job_id"),
            Job.title,
            Job.company,
            (1.0 - distance).label("similarity_score"),
            Job.location,
            Job.work_mode,
            Job.employment_type,
            (Job.source == SYNTHETIC_SOURCE).label("is_synthetic"),
        )
        .where(
            Job.is_active.is_(True),
            Job.embedding.is_not(None),
            func.vector_norm(Job.embedding) > 0,
            *conditions,
        )
        .order_by(distance, Job.id)
        .limit(limit)
    ).mappings()
    return [SemanticJobResult.model_validate(row) for row in rows]


def search_jobs(db: Session, request: SemanticSearchRequest) -> SemanticSearchResponse:
    results = semantic_candidates(db, request.query, limit=request.limit)
    return SemanticSearchResponse(query=request.query, results=results, total_returned=len(results))
