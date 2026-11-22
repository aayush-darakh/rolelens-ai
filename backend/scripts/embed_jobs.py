import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy import select, update
from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.models import Job
from app.schemas.job import SYNTHETIC_SOURCE
from app.search.documents import JOB_DOCUMENT_FIELDS, build_job_document
from app.search.embeddings import (
    DEFAULT_BATCH_SIZE,
    EmbeddingError,
    ModelUnavailable,
    encode_job_documents,
    validate_embedding,
)


@dataclass(frozen=True)
class PendingJob:
    id: UUID
    content: dict[str, str | list[str]]
    embedding: list[float] | None
    document: str


@dataclass
class EmbeddingReport:
    scanned: int = 0
    stored: int = 0
    skipped: int = 0
    failed: int = 0
    deferred: int = 0

    def summary(self) -> str:
        return (
            f"Scanned: {self.scanned} | Embedded: {self.stored} | Skipped: {self.skipped} | "
            f"Failed: {self.failed} | Deferred: {self.deferred}"
        )


def _has_valid_embedding(job: Job) -> bool:
    if job.embedding is None:
        return False
    try:
        validate_embedding(job.embedding)
    except EmbeddingError:
        return False
    return True


def _encode_batch(
    pending: list[PendingJob],
    batch_size: int,
    report: EmbeddingReport,
    progress: Callable[[str], None],
) -> list[tuple[PendingJob, list[float]]]:
    if not pending:
        return []

    try:
        vectors = encode_job_documents([job.document for job in pending], batch_size=batch_size)
        return list(zip(pending, vectors, strict=True))
    except ModelUnavailable:
        raise
    except EmbeddingError:
        # An invalid document or vector should not hide the good records in the batch.
        encoded = []
        for job in pending:
            try:
                vector = encode_job_documents([job.document], batch_size=1)[0]
            except ModelUnavailable:
                raise
            except EmbeddingError:
                report.failed += 1
                progress(f"Embedding generation failed for job {job.id}.")
            else:
                encoded.append((job, vector))
        return encoded


def _store_batch(
    db: Session,
    encoded: list[tuple[PendingJob, list[float]]],
    force: bool,
    report: EmbeddingReport,
    progress: Callable[[str], None],
) -> None:
    with db.begin():
        for job, vector in encoded:
            conditions = [Job.id == job.id, Job.source == SYNTHETIC_SOURCE]
            conditions.extend(
                getattr(Job, field).is_not_distinct_from(value)
                for field, value in job.content.items()
            )
            if not force:
                conditions.append(Job.embedding.is_not_distinct_from(job.embedding))

            try:
                with db.begin_nested():
                    saved = db.scalar(
                        update(Job)
                        .where(*conditions)
                        .values(embedding=vector, updated_at=Job.updated_at)
                        .returning(Job.id)
                        .execution_options(synchronize_session=False)
                    )
            except (DataError, IntegrityError):
                report.failed += 1
                progress(f"PostgreSQL rejected the embedding for job {job.id}.")
            else:
                if saved is None:
                    report.deferred += 1
                    progress(f"Job {job.id} changed during encoding. Rerun to pick up its vector.")
                else:
                    report.stored += 1


def embed_jobs(
    db: Session,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    force: bool = False,
    progress: Callable[[str], None] = print,
) -> EmbeddingReport:
    if not 1 <= batch_size <= 128:
        raise ValueError("batch size must be between 1 and 128")

    report = EmbeddingReport()
    last_id: UUID | None = None
    while True:
        pending = []
        with db.begin():
            page = select(Job).where(Job.source == SYNTHETIC_SOURCE).order_by(Job.id).limit(batch_size)
            if last_id is not None:
                page = page.where(Job.id > last_id)
            jobs = db.scalars(page).all()
            if not jobs:
                break

            last_id = jobs[-1].id
            report.scanned += len(jobs)
            for job in jobs:
                if not force and _has_valid_embedding(job):
                    report.skipped += 1
                    continue
                try:
                    document = build_job_document(job)
                except (TypeError, ValueError):
                    report.failed += 1
                    progress(f"Job {job.id} has invalid searchable content.")
                    continue
                content = {field: getattr(job, field) for field in JOB_DOCUMENT_FIELDS}
                pending.append(PendingJob(job.id, content, job.embedding, document))

        # Run inference outside a database transaction.
        encoded = _encode_batch(pending, batch_size, report, progress)
        if encoded:
            _store_batch(db, encoded, force, report, progress)
        progress(report.summary())

    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or refresh synthetic job embeddings.")
    parser.add_argument(
        "--batch-size", type=int, default=DEFAULT_BATCH_SIZE, help="Jobs per batch (1–128)"
    )
    parser.add_argument("--force", action="store_true", help="Re-embed jobs with valid existing vectors")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 128:
        parser.error("--batch-size must be between 1 and 128")

    try:
        with Session(get_engine()) as db:
            report = embed_jobs(db, batch_size=args.batch_size, force=args.force)
    except (SettingsError, ValidationError):
        print("Database configuration is invalid or incomplete.", file=sys.stderr)
        return 1
    except ModelUnavailable:
        print("Could not load the CPU embedding model. Check its cache and network access.", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Database operation failed. Completed batches are safe to keep.", file=sys.stderr)
        return 1

    print(f"Complete. {report.summary()}")
    return int(report.failed > 0 or report.deferred > 0)


if __name__ == "__main__":
    raise SystemExit(main())
