from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.api.account_auth import CANDIDATE_PREFIX, require_service
from app.api.authorization import Candidate, CandidateDatabase
from app.api.candidate import validate_envelope, validate_url
from app.models import Job, JobApplication
from app.schemas.job import SYNTHETIC_SOURCE
from app.schemas.preferences import ShortText

router = APIRouter(prefix=f"{CANDIDATE_PREFIX}/applications", include_in_schema=False,
                   dependencies=[Depends(require_service), Depends(validate_url), Depends(validate_envelope)])
Status = Literal["planned", "applied", "assessment", "interviewing", "offer", "accepted", "rejected", "withdrawn"]
PAGE_SIZE = 12


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Details(Input):
    company: ShortText | None = None
    title: ShortText | None = None
    external_url: AnyHttpUrl | None = None
    status: Status = "planned"
    applied_on: date | None = None
    deadline: date | None = None
    next_event_on: date | None = None
    notes: Annotated[str, StringConstraints(max_length=4000, pattern=r"^[^\x00]*$")] | None = None

    @field_validator("external_url")
    @classmethod
    def public_url(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and (value.username is not None or value.password is not None or len(str(value)) > 2048):
            raise ValueError("Use an HTTP or HTTPS URL of at most 2048 characters without credentials")
        return value

    @field_validator("applied_on", "deadline", "next_event_on", mode="before")
    @classmethod
    def calendar_date(cls, value):
        if value is not None and (not isinstance(value, str) or len(value) != 10):
            raise ValueError("Use a calendar date in YYYY-MM-DD format")
        return date.fromisoformat(value) if value is not None else None

    def changes(self) -> dict:
        values = self.model_dump(exclude_unset=True)
        if self.external_url is not None:
            values["external_url"] = str(self.external_url)
        return values


class Create(Details):
    job_id: UUID | None = None


class Identity(Input):
    id: UUID


class Edit(Details, Identity):
    pass


class ApplicationQuery(Input):
    page: int = Field(1, ge=1, le=10_000, strict=True)
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160, pattern=r"^[^\x00]*$")] = ""
    status: Status | None = None


class ApplicationRead(BaseModel):
    id: UUID
    job_id: UUID | None
    company: str
    title: str
    is_synthetic: bool
    external_url: str | None
    status: Status
    applied_on: date | None
    deadline: date | None
    next_event_on: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ApplicationPage(BaseModel):
    items: list[ApplicationRead]
    total: int
    page: int
    page_size: int


def read_record(row: JobApplication, company: str | None, title: str | None, source: str | None) -> ApplicationRead:
    return ApplicationRead(
        id=row.id, job_id=row.job_id, company=row.company or company or "", title=row.title or title or "",
        is_synthetic=source == SYNTHETIC_SOURCE, external_url=row.external_url, status=row.status,
        applied_on=row.applied_on, deadline=row.deadline, next_event_on=row.next_event_on, notes=row.notes,
        created_at=row.created_at, updated_at=row.updated_at,
    )


def owned_records(account_id: UUID):
    return select(JobApplication, Job.company, Job.title, Job.source).outerjoin(
        Job, Job.id == JobApplication.job_id,
    ).where(JobApplication.account_id == account_id)


@router.post("/create")
def create(data: Create, account: Candidate, db: CandidateDatabase) -> ApplicationRead:
    values = data.changes()
    if data.job_id is not None:
        job = db.execute(select(Job.company, Job.title).where(Job.id == data.job_id)).one_or_none()
        if job is None:
            raise HTTPException(404, "Catalog job not found")
        values.update(job_id=data.job_id, company=job.company, title=job.title)
    elif not data.company or not data.title:
        raise HTTPException(422, "Enter a company and job title for an external opportunity")
    statement = insert(JobApplication).values(account_id=account.account_id, **values).on_conflict_do_nothing(
        index_elements=[JobApplication.account_id, JobApplication.job_id],
    ).returning(JobApplication.id)
    created_id = db.scalar(statement)
    key = JobApplication.id == created_id if created_id is not None else JobApplication.job_id == data.job_id
    row = db.execute(owned_records(account.account_id).where(key)).one_or_none()
    if row is None:
        raise HTTPException(409, "Application changed concurrently. Retry the request")
    return read_record(*row)


@router.post("/list")
def list_applications(data: ApplicationQuery, account: Candidate, db: CandidateDatabase) -> ApplicationPage:
    query = owned_records(account.account_id)
    if data.status:
        query = query.where(JobApplication.status == data.status)
    if data.search:
        query = query.where(or_(
            func.coalesce(JobApplication.company, Job.company).icontains(data.search, autoescape=True),
            func.coalesce(JobApplication.title, Job.title).icontains(data.search, autoescape=True),
        ))
    rows = db.execute(query.order_by(JobApplication.updated_at.desc(), JobApplication.id.desc())
                      .offset((data.page - 1) * PAGE_SIZE).limit(PAGE_SIZE))
    items = [read_record(*row) for row in rows]
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    return ApplicationPage(items=items, total=total, page=data.page, page_size=PAGE_SIZE)


@router.post("/stats")
def stats(data: Input, account: Candidate, db: CandidateDatabase) -> dict[str, int]:
    rows = db.execute(select(JobApplication.status, func.count()).where(
        JobApplication.account_id == account.account_id,
    ).group_by(JobApplication.status))
    return {status: count for status, count in rows}


@router.post("/edit")
def edit(data: Edit, account: Candidate, db: CandidateDatabase) -> ApplicationRead:
    row = db.execute(owned_records(account.account_id).where(JobApplication.id == data.id)
                     .with_for_update(of=JobApplication)).one_or_none()
    if row is None:
        raise HTTPException(404, "Application not found")
    application, *_ = row
    changes = data.changes()
    changes.pop("id")
    if any(field in changes and changes[field] is None for field in ("company", "title")):
        raise HTTPException(422, "Company and title cannot be blank")
    for field, value in changes.items():
        setattr(application, field, value)
    db.flush()
    return read_record(*row)


@router.post("/delete", status_code=204)
def delete(data: Identity, account: Candidate, db: CandidateDatabase) -> None:
    application = db.scalar(select(JobApplication).where(
        JobApplication.id == data.id, JobApplication.account_id == account.account_id,
    ).with_for_update())
    if application is None:
        raise HTTPException(404, "Application not found")
    db.delete(application)
