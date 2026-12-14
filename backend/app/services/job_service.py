from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, defer

from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE, JobPage, JobQuery, JobRead, SyntheticJobRecord
from app.search.documents import JOB_DOCUMENT_FIELDS

IngestionOutcome = Literal["inserted", "updated", "unchanged"]


def upsert_job(db: Session, record: SyntheticJobRecord) -> IngestionOutcome:
    values = record.model_dump(exclude={"category", "is_synthetic"})
    inserted_id = db.scalar(
        insert(Job)
        .values(**values)
        .on_conflict_do_nothing(index_elements=[Job.source, Job.source_job_id])
        .returning(Job.id)
    )
    if inserted_id is not None:
        return "inserted"

    job = db.scalars(
        select(Job)
        .options(defer(Job.embedding))
        .where(Job.source == record.source, Job.source_job_id == record.source_job_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).one()
    if not apply_job_changes(job, values):
        return "unchanged"
    db.flush()
    return "updated"


def apply_job_changes(job: Job, values: dict) -> bool:
    changes = {field: value for field, value in values.items() if getattr(job, field) != value}
    for field, value in changes.items():
        setattr(job, field, value)
    if any(field in changes for field in JOB_DOCUMENT_FIELDS):
        job.embedding = None
    return bool(changes)


def list_jobs(db: Session, filters: JobQuery, *, search: str = "", synthetic: bool | None = None) -> JobPage:
    conditions = []
    if filters.active is not None:
        conditions.append(Job.is_active == filters.active)
    if filters.location is not None:
        conditions.append(Job.location.icontains(filters.location, autoescape=True))
    if filters.work_mode is not None:
        conditions.append(Job.work_mode == filters.work_mode)
    if filters.employment_type is not None:
        conditions.append(Job.employment_type == filters.employment_type)
    if search:
        conditions.append(or_(*(field.icontains(search, autoescape=True)
                                for field in (Job.title, Job.company, Job.source, Job.source_job_id))))
    if synthetic is not None:
        conditions.append(Job.source == SYNTHETIC_SOURCE if synthetic else Job.source != SYNTHETIC_SOURCE)

    total = db.scalar(select(func.count()).select_from(Job).where(*conditions))
    jobs = db.scalars(
        select(Job)
        .options(defer(Job.embedding))
        .where(*conditions)
        .order_by(Job.created_at.desc(), Job.id)
        .offset((filters.page - 1) * filters.page_size)
        .limit(filters.page_size)
    )
    return JobPage(
        items=[JobRead.model_validate(job) for job in jobs],
        page=filters.page,
        page_size=filters.page_size,
        total=total or 0,
    )
