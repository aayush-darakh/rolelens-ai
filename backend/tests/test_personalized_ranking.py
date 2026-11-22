from uuid import UUID

import pytest

from app.schemas.search import HybridJobResult
from app.search.filters import JobEligibility
from app.search.explanations import explain_recommendation
from app.search.ranking import MAX_RRF, JobSkills, add_relevant_role_context, rerank_jobs


def hit(number: int, title: str, rrf_score: float = MAX_RRF) -> HybridJobResult:
    return HybridJobResult(
        job_id=UUID(int=number),
        title=title,
        company="Fictional Company",
        location=None,
        work_mode=None,
        employment_type=None,
        is_synthetic=True,
        rank=number,
        rrf_score=rrf_score,
        semantic_rank=1,
        keyword_rank=1,
    )


def test_weighted_ranking_and_grounded_explanations() -> None:
    candidate = hit(1, "Python Backend Engineer")
    skills = JobSkills(["PostgreSQL", "Python", "postgres"], ["Kubernetes", "Docker"])
    ranked = rerank_jobs(
        [candidate], {candidate.job_id: skills}, ["postgres", "k8s"], ["Python Backend Developer"]
    )[0]
    assert ranked.components.model_dump() == {
        "normalized_rrf": 1.0,
        "required_skill_coverage": 0.5,
        "preferred_skill_coverage": 0.5,
        "preferred_role_relevance": 1.0,
    }
    assert ranked.score == pytest.approx(0.60 + 0.25 / 2 + 0.10 / 2 + 0.05)
    explanation = explain_recommendation(ranked, JobEligibility(True, [], [], []))
    assert explanation.matched_required_skills == ["postgresql"]
    assert explanation.required_skills_not_listed == ["python"]
    assert explanation.matched_preferred_skills == ["kubernetes"]
    assert explanation.preferred_role_alignment.matched_title_terms == ["backend", "python"]
    assert "Not listed in your profile (python)." in explanation.reasons


def test_empty_skills_and_generic_titles_add_no_points_and_ties_use_uuid() -> None:
    candidates = [hit(2, "Frontend Engineer", MAX_RRF / 2), hit(1, "Frontend Engineer", MAX_RRF / 2)]
    ranked = rerank_jobs(
        candidates,
        {candidate.job_id: JobSkills([], []) for candidate in candidates},
        [],
        ["Backend Engineer"],
    )
    assert [result.hit.job_id.int for result in ranked] == [1, 2]
    assert [result.score for result in ranked] == pytest.approx([0.30, 0.30])
    assert all(not result.skill_matches.required_not_listed for result in ranked)


def test_retrieval_role_context_is_relevant_and_bounded() -> None:
    query = "Python internship"
    roles = ["Python Backend Engineer", "Frontend Engineer", "Python API Developer", "Python ML Engineer"]
    assert add_relevant_role_context(query, roles).splitlines() == [
        query, "Python Backend Engineer", "Python API Developer"
    ]
    long_query = query + " " + "z" * (499 - len(query))
    assert add_relevant_role_context(long_query, roles) == long_query
