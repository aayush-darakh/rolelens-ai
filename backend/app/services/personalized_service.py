from uuid import UUID

from sqlalchemy import and_, exists, select
from sqlalchemy.sql.elements import ColumnElement
from sqlalchemy.orm import Session

from app.models import Job, UserProfile
from app.schemas.constraints import HARD_CONSTRAINTS_KEY, HardConstraints, validate_hard_constraints
from app.schemas.job import SYNTHETIC_SOURCE
from app.schemas.personalized import (
    ExcludedJob,
    JobMatchEvidence,
    PersonalizedJobResult,
    PersonalizedSearchRequest,
    PersonalizedSearchResponse,
    RecommendationQuery,
)
from app.schemas.search import SearchJobMetadata
from app.search.explanations import explain_evidence, explain_recommendation
from app.search.filters import EligibilityRule, build_eligibility_rules, evaluate_job_eligibility
from app.search.hybrid import DEFAULT_CANDIDATE_LIMIT, fuse_rankings, retrieve_candidates
from app.search.ranking import (
    JobSkills,
    add_relevant_role_context,
    canonical_skill_set,
    compare_skills,
    match_role,
    rerank_jobs,
)
from app.services.profile_service import unowned_profile

MAX_EXCLUSION_EXAMPLES = 5


def _eligibility_query(rules: tuple[EligibilityRule, ...]):
    return select(
        Job.id.label("job_id"),
        Job.title,
        Job.is_active,
        Job.work_mode,
        Job.location,
        Job.employment_type,
        *(rule.result_column() for rule in rules),
    )


def _exclusion_examples(
    db: Session, rules: tuple[EligibilityRule, ...], policy: HardConstraints,
    scope: tuple[ColumnElement[bool], ...],
) -> list[ExcludedJob]:
    rows = db.execute(
        _eligibility_query(rules)
        .where(*scope, ~and_(*(rule.passes for rule in rules)))
        .order_by(Job.id)
        .limit(MAX_EXCLUSION_EXAMPLES)
    ).mappings()
    examples = []
    for row in rows:
        eligibility = evaluate_job_eligibility(row, rules, policy)
        examples.append(
            ExcludedJob(
                job_id=row["job_id"],
                title=row["title"],
                evaluated_constraints=eligibility.evaluated_constraints,
                reasons=eligibility.reasons,
            )
        )
    return examples


def _recommendations(
    db: Session,
    request: RecommendationQuery,
    profile: UserProfile,
    rules: tuple[EligibilityRule, ...],
    policy: HardConstraints,
    additional_policy: HardConstraints | None,
    scope: tuple[ColumnElement[bool], ...],
) -> list[PersonalizedJobResult]:
    conditions = scope + tuple(rule.passes for rule in rules)
    if additional_policy is not None:
        conditions += tuple(rule.passes for rule in build_eligibility_rules(additional_policy))
    if not db.scalar(select(exists().where(*conditions))):
        return []

    query = add_relevant_role_context(request.query, profile.preferred_roles)
    keyword, semantic = retrieve_candidates(db, query, conditions=conditions)
    fused = fuse_rankings(keyword, semantic, limit=2 * DEFAULT_CANDIDATE_LIMIT)
    if not fused:
        return []

    # Recheck eligibility and read current evidence without loading vectors.
    rows = db.execute(
        _eligibility_query(rules)
        .add_columns(
            Job.company,
            Job.required_skills,
            Job.preferred_skills,
            (Job.source == SYNTHETIC_SOURCE).label("is_synthetic"),
        )
        .where(Job.id.in_([hit.job_id for hit in fused]), *conditions)
    ).mappings()
    evidence = {row["job_id"]: row for row in rows}
    hits = [
        hit.model_copy(update=SearchJobMetadata.model_validate(evidence[hit.job_id]).model_dump())
        for hit in fused
        if hit.job_id in evidence
    ]
    skills = {
        job_id: JobSkills(row["required_skills"], row["preferred_skills"])
        for job_id, row in evidence.items()
    }
    ranked = rerank_jobs(hits, skills, profile.candidate_skills, profile.preferred_roles)
    results = []
    for rank, job in enumerate(ranked[:request.limit], start=1):
        eligibility = evaluate_job_eligibility(evidence[job.hit.job_id], rules, policy)
        results.append(
            PersonalizedJobResult(
                **(job.hit.model_dump() | {"rank": rank}),
                retrieval_rank=job.hit.rank,
                ranking_score=job.score,
                score_breakdown=job.components,
                explanation=explain_recommendation(job, eligibility),
            )
        )
    return results


def search_personalized(
    db: Session,
    request: PersonalizedSearchRequest,
    *,
    additional_policy: HardConstraints | None = None,
    synthetic_only: bool = False,
) -> PersonalizedSearchResponse | None:
    profile = db.scalar(unowned_profile(request.profile_id))
    if profile is None:
        return None
    return search_for_profile(db, request, profile, additional_policy=additional_policy, synthetic_only=synthetic_only)


def search_for_profile(
    db: Session,
    request: RecommendationQuery,
    profile: UserProfile,
    *,
    additional_policy: HardConstraints | None = None,
    synthetic_only: bool = False,
) -> PersonalizedSearchResponse:
    policy = validate_hard_constraints(profile.constraints.get(HARD_CONSTRAINTS_KEY, {}))
    rules = build_eligibility_rules(policy)
    scope = (Job.source == SYNTHETIC_SOURCE,) if synthetic_only else ()
    results = _recommendations(db, request, profile, rules, policy, additional_policy, scope)
    return PersonalizedSearchResponse(
        profile_id=profile.id,
        query=request.query,
        results=results,
        total_returned=len(results),
        evaluated_constraints=[rule.name for rule in rules],
        exclusions=_exclusion_examples(db, rules, policy, scope) if request.include_exclusions else [],
    )


def explain_job_match(db: Session, profile_id: UUID, job_id: UUID, *, synthetic_only: bool = False) -> JobMatchEvidence | None:
    profile = db.scalar(unowned_profile(profile_id))
    if profile is None:
        return None
    return explain_for_profile(db, profile, job_id, synthetic_only=synthetic_only)


def explain_for_profile(db: Session, profile: UserProfile, job_id: UUID, *, synthetic_only: bool = False) -> JobMatchEvidence | None:
    policy = validate_hard_constraints(profile.constraints.get(HARD_CONSTRAINTS_KEY, {}))
    rules = build_eligibility_rules(policy)
    scope = (Job.source == SYNTHETIC_SOURCE,) if synthetic_only else ()
    row = db.execute(
        _eligibility_query(rules)
        .add_columns(Job.required_skills, Job.preferred_skills)
        .where(Job.id == job_id, *scope)
    ).mappings().one_or_none()
    if row is None:
        return None
    eligibility = evaluate_job_eligibility(row, rules, policy)
    matches = compare_skills(
        JobSkills(row["required_skills"], row["preferred_skills"]),
        canonical_skill_set(profile.candidate_skills),
    )
    role = match_role(row["title"], profile.preferred_roles)
    return JobMatchEvidence(
        job_id=job_id,
        title=row["title"],
        eligible=eligibility.eligible,
        evaluated_constraints=eligibility.evaluated_constraints,
        exclusions=eligibility.reasons,
        required_skill_coverage=matches.required_coverage,
        preferred_skill_coverage=matches.preferred_coverage,
        explanation=explain_evidence(matches, role, eligibility),
    )
