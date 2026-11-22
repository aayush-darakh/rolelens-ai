from datetime import UTC, datetime
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy.orm import Session

from app.core.config import EMBEDDING_DIMENSION
from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE
from app.search.embeddings import EmbeddingError
from scripts import embed_jobs

pytestmark = pytest.mark.usefixtures("isolated_jobs")

FIRST_VECTOR = [1.0, 0.0] + [0.0] * (EMBEDDING_DIMENSION - 2)
SECOND_VECTOR = [0.0, 1.0] + [0.0] * (EMBEDDING_DIMENSION - 2)
JOB_UPDATED_AT = datetime(2025, 1, 1, tzinfo=UTC)


def add_job(
    db: Session, number: int, *, embedding: list[float] | None = None, is_active: bool = True
) -> UUID:
    job_id = UUID(int=number)
    with db.begin():
        db.add(
            Job(
                id=job_id,
                source=SYNTHETIC_SOURCE,
                source_job_id=str(job_id),
                title=f"Job {number}",
                company="Fictional Company",
                description="Help build backend APIs.",
                location="Pune, India",
                embedding=embedding,
                is_active=is_active,
                updated_at=JOB_UPDATED_AT,
            )
        )
    return job_id


def test_embedding_storage_skip_force_and_metadata(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    active_id = add_job(db_session, 1)
    inactive_id = add_job(db_session, 2, embedding=[0.0] * EMBEDDING_DIMENSION, is_active=False)
    encode = Mock(side_effect=lambda documents, **kwargs: [FIRST_VECTOR] * len(documents))
    monkeypatch.setattr(embed_jobs, "encode_job_documents", encode)
    report = embed_jobs.embed_jobs(db_session, batch_size=2)
    assert (report.scanned, report.stored, report.skipped, report.failed) == (2, 2, 0, 0)
    encode.assert_called_once()

    with db_session.begin():
        active = db_session.get(Job, active_id)
        inactive = db_session.get(Job, inactive_id)
        assert active.embedding == inactive.embedding == FIRST_VECTOR
        assert active.updated_at == inactive.updated_at == JOB_UPDATED_AT
        assert active.title == "Job 1" and active.location == "Pune, India"
        assert not inactive.is_active

    encode.reset_mock()
    report = embed_jobs.embed_jobs(db_session)
    assert (report.stored, report.skipped) == (0, 2)
    encode.assert_not_called()

    encode.side_effect = lambda documents, **kwargs: [SECOND_VECTOR] * len(documents)
    report = embed_jobs.embed_jobs(db_session, force=True, batch_size=1)
    assert (report.stored, report.skipped) == (2, 0)
    assert encode.call_count == 2
    with db_session.begin():
        assert db_session.get(Job, active_id).embedding == SECOND_VECTOR


def test_embedding_writer_skips_content_changed_after_read(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = add_job(db_session, 1)

    def encode(documents, *, batch_size):
        with db_session.begin():
            db_session.get(Job, job_id).description = "A new job description"
        return [FIRST_VECTOR]

    monkeypatch.setattr(embed_jobs, "encode_job_documents", encode)
    report = embed_jobs.embed_jobs(db_session)
    assert (report.stored, report.deferred, report.failed) == (0, 1, 0)
    with db_session.begin():
        job = db_session.get(Job, job_id)
        assert job.embedding is None and job.description == "A new job description"


def test_embedding_batch_saves_good_record_when_one_record_fails(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad_id = add_job(db_session, 1)
    good_id = add_job(db_session, 2)

    def encode(documents, *, batch_size):
        if any("Title: Job 1" in document for document in documents):
            raise EmbeddingError("Invalid model output")
        return [FIRST_VECTOR]

    monkeypatch.setattr(embed_jobs, "encode_job_documents", encode)
    report = embed_jobs.embed_jobs(db_session)
    assert (report.stored, report.failed) == (1, 1)
    with db_session.begin():
        assert db_session.get(Job, bad_id).embedding is None
        assert db_session.get(Job, good_id).embedding == FIRST_VECTOR
