import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from uuid import UUID

from app.schemas.personalized import RankingComponents, RoleAlignment
from app.schemas.preferences import normalize_skills
from app.schemas.search import HybridJobResult
from app.search.hybrid import RRF_K

MAX_RRF = 2 / (RRF_K + 1)
_ROLE_TOKEN = re.compile(r"[^\W_]+(?:[+#]+)?")
_GENERIC_ROLE_TERMS = {
    "a", "an", "and", "developer", "engineer", "engineering", "for",
    "intern", "internship", "junior", "of", "role", "senior", "the",
}


@dataclass(frozen=True)
class JobSkills:
    required: list[str]
    preferred: list[str]


@dataclass(frozen=True)
class SkillMatches:
    matched_required: list[str]
    required_not_listed: list[str]
    matched_preferred: list[str]
    required_coverage: float
    preferred_coverage: float


@dataclass(frozen=True)
class RankedJob:
    hit: HybridJobResult
    skill_matches: SkillMatches
    role_alignment: RoleAlignment
    components: RankingComponents
    score: float


def _role_terms(text: str) -> set[str]:
    return set(_ROLE_TOKEN.findall(text.casefold())) - _GENERIC_ROLE_TERMS


def add_relevant_role_context(query: str, preferred_roles: Sequence[str]) -> str:
    """Append at most two distinct, overlapping soft role preferences."""
    query_terms = _role_terms(query)
    context = []
    seen = set()
    length = len(query)
    for role in preferred_roles:
        if not isinstance(role, str):
            continue
        label = " ".join(role.split())
        normalized = label.casefold()
        if (
            normalized in seen
            or normalized in query.casefold()
            or not query_terms.intersection(_role_terms(label))
            or length + len(label) + 1 > 500
        ):
            continue
        seen.add(normalized)
        context.append(label)
        length += len(label) + 1
        if len(context) == 2:
            break
    return "\n".join((query, *context))


def match_role(title: str, preferred_roles: Sequence[str]) -> RoleAlignment:
    title_terms = _role_terms(title)
    best = RoleAlignment()
    for role in preferred_roles:
        if not isinstance(role, str):
            continue
        role_terms = _role_terms(role)
        matched = title_terms & role_terms
        fraction = len(matched) / len(role_terms) if role_terms else 0.0
        if fraction > best.score:
            best = RoleAlignment(
                preferred_role=role, matched_title_terms=sorted(matched), score=fraction
            )
    return best


def canonical_skill_set(skills: Sequence[str]) -> set[str]:
    return set(normalize_skills([skill for skill in skills if isinstance(skill, str) and skill.strip()]))


def compare_skills(job: JobSkills, candidate_skills: set[str]) -> SkillMatches:
    required = canonical_skill_set(job.required)
    preferred = canonical_skill_set(job.preferred)
    matched_required = required & candidate_skills
    matched_preferred = preferred & candidate_skills
    return SkillMatches(
        matched_required=sorted(matched_required),
        required_not_listed=sorted(required - candidate_skills),
        matched_preferred=sorted(matched_preferred),
        required_coverage=len(matched_required) / len(required) if required else 0.0,
        preferred_coverage=len(matched_preferred) / len(preferred) if preferred else 0.0,
    )


def rerank_jobs(
    candidates: Sequence[HybridJobResult],
    job_skills: Mapping[UUID, JobSkills],
    candidate_skills: Sequence[str],
    preferred_roles: Sequence[str],
) -> list[RankedJob]:
    skills = canonical_skill_set(candidate_skills)
    ranked = []
    for hit in candidates:
        matches = compare_skills(job_skills[hit.job_id], skills)
        role = match_role(hit.title, preferred_roles)
        components = RankingComponents(
            normalized_rrf=hit.rrf_score / MAX_RRF,
            required_skill_coverage=matches.required_coverage,
            preferred_skill_coverage=matches.preferred_coverage,
            preferred_role_relevance=role.score,
        )
        score = (
            0.60 * components.normalized_rrf
            + 0.25 * components.required_skill_coverage
            + 0.10 * components.preferred_skill_coverage
            + 0.05 * components.preferred_role_relevance
        )
        ranked.append(RankedJob(hit, matches, role, components, score))
    return sorted(ranked, key=lambda item: (-item.score, item.hit.job_id))
