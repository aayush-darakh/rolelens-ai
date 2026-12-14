from datetime import datetime
from math import isfinite
from typing import Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator, model_validator

from app.schemas.constraints import HardConstraints
from app.schemas.preferences import EmploymentType, ShortText, SkillList, WorkMode


def validate_constraint_json(value: JsonValue) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            validate_constraint_json(key)
            validate_constraint_json(item)
    elif isinstance(value, list):
        for item in value:
            validate_constraint_json(item)
    elif isinstance(value, str):
        if "\x00" in value:
            raise ValueError("constraint text must not contain null characters")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError("constraint text must be valid Unicode") from None
    elif isinstance(value, float) and not isfinite(value):
        raise ValueError("constraint numbers must be finite")


class ProfileConstraints(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)

    __pydantic_extra__: dict[str, JsonValue] = Field(init=False)
    employment_types: list[EmploymentType] = Field(default_factory=list, max_length=20)
    hard_constraints: HardConstraints = Field(default_factory=HardConstraints)

    @field_validator("employment_types")
    @classmethod
    def deduplicate_employment_types(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    @model_validator(mode="after")
    def check_constraint_text(self) -> Self:
        validate_constraint_json(self.model_extra or {})
        return self


class ProfileCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    preferred_roles: list[ShortText] = Field(default_factory=list, max_length=50)
    candidate_skills: SkillList = Field(default_factory=list)
    location_preferences: list[ShortText] = Field(default_factory=list, max_length=50)
    work_mode_preferences: list[WorkMode] = Field(default_factory=list, max_length=20)
    constraints: ProfileConstraints = Field(default_factory=ProfileConstraints)

    @field_validator("preferred_roles", "location_preferences", "work_mode_preferences")
    @classmethod
    def deduplicate_preferences(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))


class ProfilePatch(ProfileCreate):
    """Update supplied preferences and merge each supplied hard-constraint field."""


class CandidateConstraints(ProfileConstraints):
    model_config = ConfigDict(extra="forbid")


class CandidateProfilePatch(ProfilePatch):
    constraints: CandidateConstraints = Field(default_factory=CandidateConstraints)


class ProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    preferred_roles: list[str]
    candidate_skills: list[str]
    location_preferences: list[str]
    work_mode_preferences: list[str]
    constraints: dict[str, JsonValue]
    created_at: datetime
    updated_at: datetime


class PreferenceEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_profile_id: UUID
    changed_field: str
    previous_value: JsonValue
    new_value: JsonValue
    changed_at: datetime


class CandidateProfileRead(ProfileRead):
    onboarding_completed_at: datetime | None


class CandidateProfileSave(BaseModel):
    profile: CandidateProfileRead
    changed: bool
