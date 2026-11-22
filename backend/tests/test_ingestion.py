from collections import Counter
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE, SyntheticJobRecord
from scripts import DEFAULT_DATASET
from scripts.generate_jobs import generate_jobs
from scripts.ingest_jobs import ingest_records, load_dataset
from scripts.job_catalog import ROLES


def make_record() -> dict[str, object]:
    return {
        "source": SYNTHETIC_SOURCE,
        "source_job_id": f"ingestion-test-{uuid4()}",
        "category": "python-backend",
        "is_synthetic": True,
        "title": "Python API Engineer",
        "company": "Bramblevane Labs",
        "description": "Build REST APIs and write integration tests.",
        "location": " Pune, India ",
        "work_mode": " ON_SITE ",
        "employment_type": "Full Time",
        "required_skills": ["Python", " Postgres ", "postgresql"],
        "preferred_skills": ["Docker"],
        "is_active": True,
    }


def test_dataset_is_reproducible_valid_and_diverse() -> None:
    generated = generate_jobs()
    assert generated == load_dataset(DEFAULT_DATASET)
    assert Counter(job["category"] for job in generated) == {category: 25 for category in ROLES}
    assert len({job["source_job_id"] for job in generated}) == 200
    assert len({job["description"] for job in generated}) == 200
    assert sum(job["is_active"] is False for job in generated) == 20
    assert sum(
        any(job[field] is None for field in ("location", "work_mode", "employment_type"))
        for job in generated
    ) == 24
    for job in generated:
        SyntheticJobRecord.model_validate(job)
        assert job["is_synthetic"] is True and job["source"] == SYNTHETIC_SOURCE


def test_ingestion_reports_invalid_and_duplicate_rows(db_session: Session) -> None:
    record = make_record()
    report = ingest_records(db_session, [record | {"work_mode": "office"}, record, record])
    assert (report.inserted, report.updated, report.unchanged, report.failed) == (1, 0, 0, 2)
    assert "Record 1: work_mode" in report.errors[0]
    assert "duplicate dataset key" in report.errors[1]

    with db_session.begin():
        job = db_session.scalars(select(Job).where(Job.source_job_id == record["source_job_id"])).one()
        assert job.required_skills == ["postgresql", "python"]
        assert job.location == "Pune, India"
        assert job.work_mode == "onsite"
        assert job.employment_type == "full-time"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("title", "Python Developer"),
        ("description", "Build APIs and implement database migrations."),
        ("required_skills", ["fastapi", "python"]),
        ("preferred_skills", ["docker", "redis"]),
    ],
)
def test_ingestion_is_idempotent_and_invalidates_only_changed_content(
    db_session: Session, field: str, value: object
) -> None:
    record = make_record()
    matching_job = select(Job).where(Job.source_job_id == record["source_job_id"])
    assert ingest_records(db_session, [record]).inserted == 1
    embedding = [0.125] * 384
    with db_session.begin():
        job = db_session.scalars(matching_job).one()
        original_id = job.id
        job.embedding = embedding

    equivalent = record | {"required_skills": ["postgresql", "PYTHON"]}
    assert ingest_records(db_session, [equivalent]).unchanged == 1
    with db_session.begin():
        assert db_session.get(Job, original_id).embedding == embedding

    inactive = equivalent | {
        "is_active": False,
        "work_mode": "hybrid",
        "company": "Avenquill Systems",
        "location": "Bengaluru, India",
        "employment_type": "contract",
    }
    assert ingest_records(db_session, [inactive]).updated == 1
    with db_session.begin():
        job = db_session.get(Job, original_id)
        assert not job.is_active and job.work_mode == "hybrid"
        assert job.company == "Avenquill Systems"
        assert job.location == "Bengaluru, India" and job.employment_type == "contract"
        assert job.embedding == embedding

    revised = inactive | {field: value}
    assert ingest_records(db_session, [revised]).updated == 1
    with db_session.begin():
        job = db_session.get(Job, original_id)
        assert getattr(job, field) == value and job.embedding is None
        assert db_session.scalar(select(func.count()).select_from(matching_job.subquery())) == 1
