from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool

from app.schemas.search import HybridJobResult, SearchRequest

ConstraintName = Literal["active", "work_mode", "location", "employment_type"]
ExclusionCode = Literal[
    "inactive_job",
    "work_mode_unknown",
    "work_mode_not_allowed",
    "location_unknown",
    "location_not_allowed",
    "employment_type_unknown",
    "employment_type_not_allowed",
]


class RecommendationQuery(SearchRequest):
    include_exclusions: StrictBool = False


class PersonalizedSearchRequest(RecommendationQuery):
    profile_id: UUID


class SatisfiedConstraint(BaseModel):
    constraint: ConstraintName
    message: str


class ExclusionReason(BaseModel):
    constraint: ConstraintName
    code: ExclusionCode
    message: str
    job_value: str | bool | None


class ExcludedJob(BaseModel):
    job_id: UUID
    title: str
    eligible: Literal[False] = False
    evaluated_constraints: list[ConstraintName]
    reasons: list[ExclusionReason]


class RoleAlignment(BaseModel):
    preferred_role: str | None = None
    matched_title_terms: list[str] = Field(default_factory=list)
    score: float = Field(default=0, ge=0, le=1)


class RankingComponents(BaseModel):
    normalized_rrf: float = Field(ge=0, le=1)
    required_skill_coverage: float = Field(ge=0, le=1)
    preferred_skill_coverage: float = Field(ge=0, le=1)
    preferred_role_relevance: float = Field(ge=0, le=1)


class RecommendationExplanation(BaseModel):
    matched_required_skills: list[str]
    required_skills_not_listed: list[str]
    matched_preferred_skills: list[str]
    preferred_role_alignment: RoleAlignment
    satisfied_hard_constraints: list[SatisfiedConstraint]
    reasons: list[str]


class PersonalizedJobResult(HybridJobResult):
    retrieval_rank: int = Field(ge=1)
    ranking_score: float = Field(ge=0, le=1)
    score_breakdown: RankingComponents
    explanation: RecommendationExplanation


class PersonalizedSearchResponse(BaseModel):
    profile_id: UUID
    query: str
    results: list[PersonalizedJobResult]
    total_returned: int
    evaluated_constraints: list[ConstraintName]
    exclusions: list[ExcludedJob]


class JobMatchEvidence(BaseModel):
    job_id: UUID
    title: str
    eligible: bool
    evaluated_constraints: list[ConstraintName]
    exclusions: list[ExclusionReason]
    required_skill_coverage: float = Field(ge=0, le=1)
    preferred_skill_coverage: float = Field(ge=0, le=1)
    explanation: RecommendationExplanation
