from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.models import Job
from app.schemas.evaluation import ConstraintCase, ConstraintEvaluation
from app.schemas.personalized import PersonalizedSearchRequest, PersonalizedSearchResponse
from app.schemas.profile import ProfileCreate, ProfilePatch
from app.search.hybrid import DEFAULT_CANDIDATE_LIMIT, retrieve_candidates
from app.services.personalized_service import explain_job_match, search_personalized
from app.services.profile_service import create_profile, get_profile_history, update_profile

CONSTRAINT_QUERY = "Python API"

PROBES = (
    (1, "remote", "internship", None, True),
    (2, "onsite", "internship", "Pune, India", True),
    (3, "onsite", "full-time", "Mumbai, India", True),
    (4, "hybrid", "contract", "Pune, India", True),
    (5, None, "internship", "Pune, India", True),
    (6, "remote", None, None, True),
    (7, "onsite", "internship", None, True),
    (8, "onsite", "internship", "Pune, India", False),
    (9, "remote", "full-time", "Remote", True),
)


def probe_job(number, mode, employment, location, active, vector: list[float]) -> Job:
    # Identical search evidence creates deterministic ties resolved by ascending UUID.
    return Job(id=UUID(int=number), source="evaluation-probe", source_job_id=str(number),
               title="Python API Engineer", company="Evaluation fixture", description="Build Python API endpoints.",
               location=location, work_mode=mode, employment_type=employment, required_skills=["Python"],
               preferred_skills=[], is_active=active, embedding=vector)


def observe_case(case_id: str, name: str, observations: Sequence[tuple[PersonalizedSearchResponse, set[int]]],
                 evidence: str, extra_check: bool = True) -> ConstraintCase:
    violations = 0
    returned_jobs = 0
    exact = True
    for response, eligible in observations:
        returned = [hit.job_id.int for hit in response.results]
        returned_jobs += len(returned)
        violations += sum(job_id not in eligible for job_id in returned)
        exact &= set(returned) == eligible and len(returned) == len(eligible)
    if not exact or not extra_check:
        evidence += " At least one expected result or supporting check failed."
    return ConstraintCase(id=case_id, name=name, passed=exact and extra_check, returned_jobs=returned_jobs,
                          violations=violations, evidence=evidence)


def run_cases(db: Session, vector: list[float]) -> list[ConstraintCase]:
    with db.begin():
        db.add_all(probe_job(*probe, vector) for probe in PROBES)

    def profile_for(policy: dict) -> UUID:
        return create_profile(db, ProfileCreate.model_validate({"constraints": {"hard_constraints": policy}})).id

    def search(profile_id: UUID) -> PersonalizedSearchResponse:
        with db.begin():
            result = search_personalized(db, PersonalizedSearchRequest(profile_id=profile_id, query=CONSTRAINT_QUERY, limit=20))
            if result is None:
                raise ValueError("Evaluation profile unavailable")
            return result

    def exclusion_codes(profile_id: UUID, job: int) -> set[str]:
        with db.begin():
            result = explain_job_match(db, profile_id, UUID(int=job))
            return {reason.code for reason in result.exclusions} if result is not None and not result.eligible else set()

    pune = {"work_modes": ["onsite"], "locations": ["Pune"]}
    cases = [
        observe_case("remote", "Remote only", [(search(profile_for({"work_modes": ["remote"]})), {1, 6, 9})],
                     "Only remote listings qualify, including those without a location."),
        observe_case("internship", "Internships only", [(search(profile_for({"employment_types": ["internship"]})), {1, 2, 5, 7})],
                     "Missing employment metadata and non-internships are excluded."),
        observe_case("onsite-city", "On-site in one city", [(search(profile_for(pune)), {2})],
                     "City-only Pune matches Pune, India and excludes Mumbai, hybrid, and missing locations."),
        observe_case("mixed", "Remote or on-site in one city", [
            (search(profile_for({**pune, "work_modes": ["remote", "onsite"]})), {1, 2, 6, 9})],
            "Remote jobs satisfy the location exception. On-site jobs must match Pune."),
    ]
    strict = profile_for({**pune, "employment_types": ["internship"]})
    unknown = ((5, "work_mode_unknown"), (6, "employment_type_unknown"), (7, "location_unknown"))
    cases.append(observe_case("unknown", "Missing mandatory metadata", [(search(strict), {2})],
                              "Checked independent missing-mode, missing-employment, and missing-location probes and reason codes.",
                              all(code in exclusion_codes(strict, job) for job, code in unknown)))
    unrestricted = profile_for({})
    cases.append(observe_case("inactive", "Inactive job exclusion", [(search(unrestricted), {1, 2, 3, 4, 5, 6, 7, 9})],
                              "An inactive listing with identical search evidence is excluded even without candidate restrictions.",
                              "inactive_job" in exclusion_codes(unrestricted, 8)))
    cases.append(observe_case("empty", "No eligible matches", [(search(profile_for({"locations": ["Absent Evaluation City"]})), set())],
                              "A location outside the fixture returned zero jobs without relaxing eligibility."))

    editing = profile_for({"work_modes": ["onsite"], "employment_types": ["internship"]})
    before = search(editing)
    saved = update_profile(db, editing, ProfilePatch.model_validate({"constraints": {"hard_constraints": {"work_modes": ["remote"]}}}))
    after = search(editing)
    with db.begin():
        audit = get_profile_history(db, editing)
    updated = saved is not None and saved.constraints.get("hard_constraints") == {
        "work_modes": ["remote"], "employment_types": ["internship"],
    }
    cases.append(observe_case("update", "Saved preferences affect next search", [(before, {2, 7}), (after, {1})],
                              "Used the real PATCH service and checked that the internship rule survived, recommendations changed, and one audit event was recorded.",
                              bool(updated and audit and len(audit) == 1 and audit[0].changed_field == "constraints")))

    with db.begin():
        db.add_all(probe_job(number, "onsite", "full-time", "Decoy City", True, vector) for number in range(100, 145))
        db.add(probe_job(500, "onsite", "internship", "Unique Target City", True, vector))
    with db.begin():
        pools = retrieve_candidates(db, CONSTRAINT_QUERY)
    target_outside_pools = all(len(pool) == DEFAULT_CANDIDATE_LIMIT and all(hit.job_id.int != 500 for hit in pool) for pool in pools)
    eligible = profile_for({"locations": ["Unique Target City"]})
    cases.append(observe_case("pre-limit", "Filter before both top-40 pools", [(search(eligible), {500})],
                              "The eligible listing was absent from both unfiltered top-40 pools of tied probes, then returned with the location constraint.",
                              target_outside_pools))
    return cases


def evaluate_constraints(engine: Engine, vector: list[float]) -> ConstraintEvaluation:
    # Real services and PostgreSQL, with isolated temporary tables and a rolled-back outer transaction.
    with engine.connect() as connection:
        transaction = connection.begin()
        try:
            for table in ("jobs", "user_profiles", "preference_events"):
                connection.execute(text(f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL) ON COMMIT DROP"))
            connection.execute(text("SET LOCAL search_path TO pg_temp, public"))
            with Session(connection, join_transaction_mode="create_savepoint") as db:
                cases = run_cases(db, vector)
        finally:
            transaction.rollback()
    returned = sum(case.returned_jobs for case in cases)
    violations = sum(case.violations for case in cases)
    passed = sum(case.passed for case in cases)
    return ConstraintEvaluation(cases=cases, executed=len(cases), passed=passed, failed=len(cases) - passed,
                                returned_jobs=returned, violations=violations,
                                violation_rate=violations / returned if returned else None)
