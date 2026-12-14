import os
from datetime import datetime
from threading import BoundedSemaphore
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints
from sqlalchemy import insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer

from app.agent.limits import usage_snapshot
from app.api.account_auth import ADMIN_PREFIX, require_service
from app.api.authorization import AdminDatabase
from app.api.candidate import validate_envelope, validate_url
from app.models import AdminAuditEvent, Job
from app.schemas.job import JobPage, JobQuery, JobRead, JobRecord
from app.search.documents import build_job_document
from app.search.embeddings import EmbeddingError, encode_job_documents
from app.services.job_service import apply_job_changes, list_jobs

router = APIRouter(prefix=ADMIN_PREFIX, include_in_schema=False,
                   dependencies=[Depends(require_service), Depends(validate_url), Depends(validate_envelope)])
PAGE_SIZE = 20
_embedding_slot = BoundedSemaphore(1)
Status = Literal["active", "disabled"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Page(Input):
    page: int = Field(default=1, ge=1, le=10_000, strict=True)


class AccountQuery(Page):
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=36, pattern=r"^[a-fA-F0-9-]*$")] = ""
    status: Status | None = None


class CandidateStatus(Input):
    id: UUID
    status: Status


class JobIdentity(Input):
    id: UUID


class JobStatus(JobIdentity):
    is_active: StrictBool


class EditJob(JobRecord, JobIdentity):
    pass


class AdminJobQuery(JobQuery):
    page: int = Field(default=1, ge=1, le=10_000, strict=True)
    page_size: int = Field(default=PAGE_SIZE, ge=1, le=PAGE_SIZE, strict=True)
    search: Annotated[str, StringConstraints(strip_whitespace=True, max_length=160, pattern=r"^[^\x00]*$")] = ""
    synthetic: StrictBool | None = None


class AccountRead(BaseModel):
    id: UUID
    status: Status
    created_at: datetime


class AuditRead(BaseModel):
    id: UUID
    actor_account_id: UUID | None
    target_account_id: UUID | None
    job_id: UUID | None
    action: str
    created_at: datetime


@router.post("/overview")
def overview(data: Input, db: AdminDatabase):
    counts = db.scalar(text("SELECT rolelens_private.admin_totals()"))
    if counts is None:
        raise HTTPException(403, "Forbidden")
    vector = db.scalar(text("SELECT EXISTS (SELECT FROM pg_catalog.pg_extension WHERE extname = 'vector')"))
    return {"counts": counts, "ai": usage_snapshot(), "backend": "healthy",
            "database": "healthy", "pgvector": "available" if vector else "unavailable"}


@router.post("/accounts")
def accounts(data: AccountQuery, db: AdminDatabase):
    rows = db.execute(text("SELECT * FROM rolelens_private.admin_candidates(:search, :status, :offset)"),
                      {"search": data.search, "status": data.status, "offset": (data.page - 1) * PAGE_SIZE}).mappings().all()
    return {"items": [AccountRead.model_validate(row) for row in rows[:PAGE_SIZE]], "has_more": len(rows) > PAGE_SIZE}


@router.post("/account-status")
def account_status(data: CandidateStatus, db: AdminDatabase):
    if not db.scalar(text("SELECT rolelens_private.admin_candidate_status(:id, :status)"), data.model_dump()):
        raise HTTPException(404, "Candidate account not found")
    return {"status": data.status}


@router.post("/jobs")
def jobs(data: AdminJobQuery, db: AdminDatabase) -> JobPage:
    return list_jobs(db, data, search=data.search, synthetic=data.synthetic)


def _catalog_job(db: AdminDatabase, job_id: UUID) -> Job:
    job = db.scalar(select(Job).options(defer(Job.embedding)).where(Job.id == job_id).with_for_update())
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _flush_job(db: AdminDatabase, job: Job) -> JobRead:
    try:
        db.flush()
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "That source and source job ID are already in the catalog") from None
        raise
    return JobRead.model_validate(job)


@router.post("/job-create")
def job_create(data: JobRecord, db: AdminDatabase) -> JobRead:
    # Explicit columns keep inserts within the catalog grant.
    try:
        job_id = db.scalar(insert(Job.__table__).values(**data.model_dump()).returning(Job.id))
    except IntegrityError as error:
        if getattr(error.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "That source and source job ID are already in the catalog") from None
        raise
    return JobRead.model_validate(db.scalar(select(Job).options(defer(Job.embedding)).where(Job.id == job_id)))


@router.post("/job-edit")
def job_edit(data: EditJob, db: AdminDatabase) -> JobRead:
    job = _catalog_job(db, data.id)
    apply_job_changes(job, data.model_dump(exclude={"id"}))
    return _flush_job(db, job)


@router.post("/job-status")
def job_status(data: JobStatus, db: AdminDatabase) -> JobRead:
    job = _catalog_job(db, data.id)
    job.is_active = data.is_active
    return _flush_job(db, job)


@router.post("/job-embed")
def job_embed(data: JobIdentity, db: AdminDatabase):
    if os.environ.get("ROLELENS_EMBEDDING_BACKEND") != "onnx" or not os.environ.get("ROLELENS_ONNX_ARTIFACTS"):
        raise HTTPException(503, "Prepared ONNX embeddings are unavailable")
    if not _embedding_slot.acquire(blocking=False):
        raise HTTPException(429, "An embedding is already being generated")
    try:
        job = _catalog_job(db, data.id)
        try:
            job.embedding = encode_job_documents([build_job_document(job)], batch_size=1)[0]
        except (EmbeddingError, ValueError):
            raise HTTPException(503, "Could not generate the job embedding") from None
        db.flush()
        return {"embedded": True}
    finally:
        _embedding_slot.release()


@router.post("/audit")
def audit(data: Page, db: AdminDatabase):
    rows = db.execute(select(
        AdminAuditEvent.id, AdminAuditEvent.actor_account_id, AdminAuditEvent.target_account_id,
        AdminAuditEvent.details["job_id"].as_string().label("job_id"), AdminAuditEvent.action, AdminAuditEvent.created_at,
    ).order_by(AdminAuditEvent.created_at.desc(), AdminAuditEvent.id)
        .offset((data.page - 1) * PAGE_SIZE).limit(PAGE_SIZE + 1)).mappings().all()
    return {"items": [AuditRead.model_validate(row) for row in rows[:PAGE_SIZE]], "has_more": len(rows) > PAGE_SIZE}
