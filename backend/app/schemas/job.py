from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    computed_field,
    field_validator,
)

from app.schemas.preferences import EmploymentType, ShortText, SkillList, WorkMode

SYNTHETIC_SOURCE = "rolelens-synthetic"
JobCategory = Literal[
    "ai-ml",
    "python-backend",
    "full-stack",
    "data-engineering",
    "devops-cloud",
    "frontend",
    "software-internships",
    "other",
]


class JobRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: ShortText
    source_job_id: ShortText
    title: ShortText
    company: ShortText
    description: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000, pattern=r"^[^\x00]+$")
    ]
    location: ShortText | None = None
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None
    required_skills: SkillList
    preferred_skills: SkillList
    is_active: StrictBool

    @field_validator("location", "work_mode", "employment_type", mode="before")
    @classmethod
    def treat_blank_metadata_as_missing(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class SyntheticJobRecord(JobRecord):
    source: Literal["rolelens-synthetic"]
    category: JobCategory
    is_synthetic: Literal[True]


class JobQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=100)
    active: bool | None = None
    location: ShortText | None = None
    work_mode: WorkMode | None = None
    employment_type: EmploymentType | None = None


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source: str
    source_job_id: str
    title: str
    company: str
    description: str
    location: str | None
    work_mode: str | None
    employment_type: str | None
    required_skills: list[str]
    preferred_skills: list[str]
    is_active: bool
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def is_synthetic(self) -> bool:
        return self.source == SYNTHETIC_SOURCE


class JobPage(BaseModel):
    items: list[JobRead]
    page: int
    page_size: int
    total: int
