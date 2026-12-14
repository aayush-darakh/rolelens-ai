from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError

from app.api import DatabaseSession
from app.core.config import authentication_enabled
from app.schemas.constraints import InvalidHardConstraints
from app.schemas.job import JobPage, JobQuery
from app.schemas.personalized import PersonalizedSearchRequest, PersonalizedSearchResponse
from app.schemas.search import HybridSearchResponse, LexicalSearchResponse, SearchRequest
from app.schemas.semantic import SemanticSearchRequest, SemanticSearchResponse
from app.search.embeddings import EmbeddingError
from app.search.hybrid import search_hybrid
from app.search.lexical import search_lexical
from app.search.semantic import search_jobs
from app.services import job_service, personalized_service

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@contextmanager
def _search_errors() -> Iterator[None]:
    try:
        yield
    except EmbeddingError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Embedding service unavailable",
        ) from None
    except SQLAlchemyError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database unavailable",
        ) from None


@router.post("/search/semantic")
def semantic_search(payload: SemanticSearchRequest, db: DatabaseSession) -> SemanticSearchResponse:
    with _search_errors():
        return search_jobs(db, payload)


@router.post("/search/lexical")
def lexical_search(payload: SearchRequest, db: DatabaseSession) -> LexicalSearchResponse:
    with _search_errors():
        return search_lexical(db, payload)


@router.post("/search/hybrid")
def hybrid_search(payload: SearchRequest, db: DatabaseSession) -> HybridSearchResponse:
    with _search_errors():
        return search_hybrid(db, payload)


@router.post(
    "/search/personalized",
    description="Local development only. Keep this profile-based endpoint behind authorization.",
)
def personalized_search(
    payload: PersonalizedSearchRequest, db: DatabaseSession
) -> PersonalizedSearchResponse:
    with _search_errors():
        try:
            response = personalized_service.search_personalized(db, payload, synthetic_only=authentication_enabled())
        except InvalidHardConstraints as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from None
        if response is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
        return response


@router.get("")
def list_jobs(db: DatabaseSession, filters: Annotated[JobQuery, Query()]) -> JobPage:
    return job_service.list_jobs(db, filters)
