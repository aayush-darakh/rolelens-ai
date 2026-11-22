from collections.abc import Mapping
from dataclasses import dataclass

from sqlalchemy import case, false, func, or_
from sqlalchemy.sql.elements import ColumnElement

from app.models import Job
from app.schemas.constraints import HardConstraints
from app.schemas.personalized import (
    ConstraintName,
    ExclusionCode,
    ExclusionReason,
    SatisfiedConstraint,
)

_KNOWN_WORK_MODES = ("remote", "hybrid", "onsite")
_KNOWN_EMPLOYMENT_TYPES = ("internship", "full-time", "contract")
_FAILURES: dict[ConstraintName, tuple[ExclusionCode, ExclusionCode, str]] = {
    "active": ("inactive_job", "inactive_job", "active status"),
    "work_mode": ("work_mode_unknown", "work_mode_not_allowed", "work mode"),
    "location": ("location_unknown", "location_not_allowed", "location"),
    "employment_type": ("employment_type_unknown", "employment_type_not_allowed", "employment type"),
}


@dataclass(frozen=True)
class EligibilityRule:
    name: ConstraintName
    passes: ColumnElement[bool]
    unknown: ColumnElement[bool]

    @property
    def result_label(self) -> str:
        return f"eligibility_{self.name}"

    def result_column(self) -> ColumnElement[str]:
        return case(
            (self.passes, "satisfied"),
            (self.unknown, "unknown"),
            else_="excluded",
        ).label(self.result_label)


@dataclass(frozen=True)
class JobEligibility:
    eligible: bool
    evaluated_constraints: list[ConstraintName]
    satisfied: list[SatisfiedConstraint]
    reasons: list[ExclusionReason]


def _location_key(value):
    spaces = func.btrim(func.regexp_replace(value, "[[:space:]]+", " ", "g"))
    return func.lower(func.regexp_replace(spaces, " *, *", ",", "g"))


def _location_match(policy: HardConstraints, full_location, city):
    cities = [_location_key(value) for value in policy.locations if "," not in value]
    labels = [_location_key(value) for value in policy.locations if "," in value]
    matches = []
    if cities:
        matches.append(city.in_(cities))
    if labels:
        matches.append(full_location.in_(labels))
    if "remote" in policy.work_modes:
        matches.append(Job.work_mode == "remote")
    return func.coalesce(or_(*matches), false())


def build_eligibility_rules(policy: HardConstraints) -> tuple[EligibilityRule, ...]:
    rules = [EligibilityRule("active", Job.is_active.is_(True), false())]
    if policy.work_modes:
        rules.append(
            EligibilityRule(
                "work_mode",
                func.coalesce(Job.work_mode.in_(policy.work_modes), false()),
                or_(Job.work_mode.is_(None), Job.work_mode.not_in(_KNOWN_WORK_MODES)),
            )
        )
    if policy.locations:
        full_location = _location_key(Job.location)
        city = func.split_part(full_location, ",", 1)
        rules.append(
            EligibilityRule(
                "location",
                _location_match(policy, full_location, city),
                or_(full_location.is_(None), city == ""),
            )
        )
    if policy.employment_types:
        rules.append(
            EligibilityRule(
                "employment_type",
                func.coalesce(Job.employment_type.in_(policy.employment_types), false()),
                or_(
                    Job.employment_type.is_(None),
                    Job.employment_type.not_in(_KNOWN_EMPLOYMENT_TYPES),
                ),
            )
        )
    return tuple(rules)


def evaluate_job_eligibility(
    row: Mapping[str, str | bool | None],
    rules: tuple[EligibilityRule, ...],
    policy: HardConstraints,
) -> JobEligibility:
    """Explain the projected PostgreSQL predicate results for one job."""
    satisfied = []
    reasons = []
    for rule in rules:
        name = rule.name
        result = row[rule.result_label]
        unknown_code, excluded_code, label = _FAILURES[name]
        if result == "satisfied":
            if name == "active":
                message = "The listing is active."
            elif name == "location" and row["work_mode"] == "remote" and "remote" in policy.work_modes:
                message = "Explicitly allowed remote work satisfies the location exception."
            else:
                message = f"The listed {label} meets the hard constraint."
            satisfied.append(SatisfiedConstraint(constraint=name, message=message))
        else:
            if name == "active":
                message = "The listing is inactive."
            elif result == "unknown":
                message = f"The listing has no recognized {label} for this hard constraint."
            else:
                message = f"The listed {label} is outside the allowed values."
            value_key = "is_active" if name == "active" else name
            reasons.append(
                ExclusionReason(
                    constraint=name,
                    code=unknown_code if result == "unknown" else excluded_code,
                    message=message,
                    job_value=row[value_key],
                )
            )
    return JobEligibility(not reasons, [rule.name for rule in rules], satisfied, reasons)
