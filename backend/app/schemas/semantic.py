from pydantic import BaseModel, Field

from app.schemas.search import SearchJobMetadata, SearchRequest


class SemanticSearchRequest(SearchRequest):
    pass


class SemanticJobResult(SearchJobMetadata):
    similarity_score: float = Field(ge=-1, le=1, allow_inf_nan=False)


class SemanticSearchResponse(BaseModel):
    query: str
    results: list[SemanticJobResult]
    total_returned: int
