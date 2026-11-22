from app.schemas.personalized import RecommendationExplanation, RoleAlignment
from app.search.filters import JobEligibility
from app.search.ranking import RankedJob, SkillMatches


def explain_recommendation(job: RankedJob, eligibility: JobEligibility) -> RecommendationExplanation:
    channels = []
    if job.hit.keyword_rank is not None:
        channels.append("keyword")
    if job.hit.semantic_rank is not None:
        channels.append("semantic")
    return explain_evidence(job.skill_matches, job.role_alignment, eligibility, channels=channels)


def explain_evidence(
    matches: SkillMatches,
    role: RoleAlignment,
    eligibility: JobEligibility,
    *,
    channels: list[str] | None = None,
) -> RecommendationExplanation:
    reasons = []
    if channels:
        reasons.append(f"The listing appeared in the {' and '.join(channels)} candidate results.")
    if matches.matched_required:
        reasons.append(
            f"Your profile lists required skills ({', '.join(matches.matched_required)})."
        )
    if matches.required_not_listed:
        reasons.append(f"Not listed in your profile ({', '.join(matches.required_not_listed)}).")
    if matches.matched_preferred:
        reasons.append(
            f"Your profile lists preferred skills ({', '.join(matches.matched_preferred)})."
        )
    if role.matched_title_terms:
        reasons.append(
            f"The job title shares these terms with a preferred role "
            f"({', '.join(role.matched_title_terms)})."
        )

    return RecommendationExplanation(
        matched_required_skills=matches.matched_required,
        required_skills_not_listed=matches.required_not_listed,
        matched_preferred_skills=matches.matched_preferred,
        preferred_role_alignment=role,
        satisfied_hard_constraints=eligibility.satisfied,
        reasons=reasons,
    )
