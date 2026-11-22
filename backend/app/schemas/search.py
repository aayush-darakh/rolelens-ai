from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=500, pattern=r"^[^\x00]+$"
        ),
    ]
    limit: int = Field(default=5, ge=1, le=20, strict=True)


class SearchJobMetadata(BaseModel):
    job_id: UUID
    title: str
    company: str
    location: str | None
    work_mode: str | None
    employment_type: str | None
    is_synthetic: bool


class LexicalJobResult(SearchJobMetadata):
    keyword_score: float = Field(ge=0, allow_inf_nan=False)
    rank: int = Field(ge=1)


class LexicalSearchResponse(BaseModel):
    query: str
    results: list[LexicalJobResult]
    total_returned: int


class HybridJobResult(SearchJobMetadata):
    rank: int = Field(ge=1)
    rrf_score: float = Field(gt=0, allow_inf_nan=False)
    semantic_rank: int | None = Field(default=None, ge=1)
    keyword_rank: int | None = Field(default=None, ge=1)
    semantic_similarity: float | None = Field(default=None, ge=-1, le=1, allow_inf_nan=False)
    keyword_score: float | None = Field(default=None, ge=0, allow_inf_nan=False)


class HybridSearchResponse(BaseModel):
    query: str
    results: list[HybridJobResult]
    total_returned: int
