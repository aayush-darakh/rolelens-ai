from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Uuid, delete, literal, select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import defer

from app.api.account_auth import CANDIDATE_PREFIX, require_service
from app.api.authorization import Candidate, CandidateDatabase
from app.api.candidate import validate_envelope, validate_url
from app.models import Job, SavedJob, UserProfile
from app.schemas.constraints import HARD_CONSTRAINTS_KEY, InvalidHardConstraints, validate_hard_constraints
from app.schemas.job import JobRead
from app.search.filters import build_eligibility_rules
from app.search.ranking import JobSkills, canonical_skill_set, compare_skills

router = APIRouter(prefix=f"{CANDIDATE_PREFIX}/bookmarks", include_in_schema=False,
                   dependencies=[Depends(require_service), Depends(validate_url), Depends(validate_envelope)])
PAGE_SIZE = 12


class BookmarkInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: UUID


class StatusInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_ids: list[UUID] = Field(min_length=1, max_length=50)


class ListInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    before: UUID | None = None


class BookmarkRead(BaseModel):
    job: JobRead
    saved_at: datetime
    matched_skills: list[str] | None
    missing_skills: list[str] | None


def owned_bookmarks(account: Candidate):
    return select(SavedJob).where(SavedJob.account_id == account.account_id)


def candidate_profile(account: Candidate, db: CandidateDatabase):
    return db.scalar(select(UserProfile).where(UserProfile.account_id == account.account_id))


@router.post("/save")
def save(data: BookmarkInput, account: Candidate, db: CandidateDatabase) -> dict[str, bool]:
    existing = owned_bookmarks(account).where(SavedJob.job_id == data.job_id)
    if db.scalar(existing) is not None:
        return {"saved": True}

    profile = candidate_profile(account, db)
    try:
        policy = validate_hard_constraints(profile.constraints.get(HARD_CONSTRAINTS_KEY, {}) if profile else {})
    except InvalidHardConstraints:
        raise HTTPException(422, "Review your mandatory job requirements before saving.") from None
    eligible = select(literal(account.account_id, Uuid).label("account_id"), Job.id.label("job_id")).where(
        Job.id == data.job_id, *(rule.passes for rule in build_eligibility_rules(policy)),
    ).cte("eligible")
    bookmark = insert(SavedJob).from_select(["account_id", "job_id"], select(eligible)).on_conflict_do_nothing(
        index_elements=[SavedJob.account_id, SavedJob.job_id],
    ).cte("bookmark")
    if db.scalar(select(select(eligible.c.job_id).exists()).add_cte(bookmark)) or db.scalar(existing) is not None:
        return {"saved": True}
    if db.scalar(select(Job.id).where(Job.id == data.job_id)) is None:
        raise HTTPException(404, "Job not found.")
    raise HTTPException(409, "This job is inactive or no longer meets your mandatory requirements.")


@router.post("/remove")
def remove(data: BookmarkInput, account: Candidate, db: CandidateDatabase) -> dict[str, bool]:
    db.execute(delete(SavedJob).where(SavedJob.account_id == account.account_id, SavedJob.job_id == data.job_id))
    return {"saved": False}


@router.post("/status")
def status(data: StatusInput, account: Candidate, db: CandidateDatabase) -> dict[str, list[UUID]]:
    query = select(SavedJob.job_id).where(SavedJob.account_id == account.account_id, SavedJob.job_id.in_(data.job_ids))
    return {"saved_ids": list(db.scalars(query))}


class BookmarkPage(BaseModel):
    items: list[BookmarkRead]
    next_cursor: UUID | None


@router.post("/list")
def list_bookmarks(data: ListInput, account: Candidate, db: CandidateDatabase) -> BookmarkPage:
    query = select(SavedJob, Job).join(Job, SavedJob.job_id == Job.id).where(
        SavedJob.account_id == account.account_id,
    ).options(defer(Job.embedding))
    if data.before is not None:
        cursor = db.scalar(owned_bookmarks(account).where(SavedJob.job_id == data.before))
        if cursor is None:
            raise HTTPException(404, "Saved job page is no longer available.")
        query = query.where(tuple_(SavedJob.created_at, SavedJob.job_id) < (cursor.created_at, cursor.job_id))

    rows = db.execute(query.order_by(SavedJob.created_at.desc(), SavedJob.job_id.desc()).limit(PAGE_SIZE + 1)).all()
    profile = candidate_profile(account, db)
    skills = canonical_skill_set(profile.candidate_skills) if profile else None
    items = []
    for bookmark, job in rows[:PAGE_SIZE]:
        matches = compare_skills(JobSkills(job.required_skills, job.preferred_skills), skills) if skills is not None else None
        items.append(BookmarkRead(job=JobRead.model_validate(job), saved_at=bookmark.created_at,
                                  matched_skills=list(matches.matched_required) if matches else None,
                                  missing_skills=list(matches.required_not_listed) if matches else None))
    return BookmarkPage(items=items, next_cursor=items[-1].job.id if len(rows) > PAGE_SIZE else None)
