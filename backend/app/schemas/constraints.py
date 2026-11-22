from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from app.schemas.preferences import EmploymentType, ShortText, WorkMode

HARD_CONSTRAINTS_KEY = "hard_constraints"


class InvalidHardConstraints(ValueError):
    """A stored or merged hard policy failed validation."""


class HardConstraints(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_modes: list[WorkMode] = Field(default_factory=list, max_length=20)
    locations: list[ShortText] = Field(default_factory=list, max_length=50)
    employment_types: list[EmploymentType] = Field(default_factory=list, max_length=20)

    @field_validator("work_modes", "employment_types")
    @classmethod
    def unique_categories(cls, values: list[str]) -> list[str]:
        return list(dict.fromkeys(values))

    @field_validator("locations")
    @classmethod
    def normalize_locations(cls, values: list[str]) -> list[str]:
        locations = {}
        for value in values:
            parts = [" ".join(part.split()) for part in value.split(",")]
            if not all(parts):
                raise ValueError("Location labels must have nonempty comma-separated parts")
            label = ", ".join(parts)
            locations.setdefault(label.casefold(), label)
        return list(locations.values())

    @model_validator(mode="after")
    def check_remote_location_conflict(self) -> Self:
        if self.work_modes == ["remote"] and self.locations:
            raise ValueError("A location restriction conflicts with remote-only work")
        return self


def validate_hard_constraints(value: object) -> HardConstraints:
    try:
        return HardConstraints.model_validate(value)
    except ValidationError as exc:
        message = exc.errors(include_input=False, include_context=False, include_url=False)[0]["msg"]
        raise InvalidHardConstraints(message) from None
