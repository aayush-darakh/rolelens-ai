import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError
from pydantic_settings import SettingsError
from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_engine
from app.schemas.job import SyntheticJobRecord
from app.services.job_service import IngestionOutcome, upsert_job
from scripts import DEFAULT_DATASET


@dataclass
class IngestionReport:
    inserted: int
    updated: int
    unchanged: int
    errors: list[str]

    @property
    def failed(self) -> int:
        return len(self.errors)


def load_dataset(path: Path) -> list[object]:
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list):
        raise ValueError("the dataset must be a JSON array of job records")
    return records


def ingest_records(db: Session, records: list[object]) -> IngestionReport:
    counts: Counter[IngestionOutcome] = Counter()
    errors: list[str] = []
    seen: set[tuple[str, str]] = set()

    with db.begin():
        for number, raw_record in enumerate(records, start=1):
            try:
                record = SyntheticJobRecord.model_validate(raw_record)
            except ValidationError as exc:
                issues = exc.errors(include_url=False, include_context=False, include_input=False)
                details = "; ".join(
                    f"{'.'.join(map(str, issue['loc'])) or 'record'}: {issue['msg']}"
                    for issue in issues
                )
                errors.append(f"Record {number}: {details}")
                continue

            key = (record.source, record.source_job_id)
            if key in seen:
                errors.append(f"Record {number} ({record.source_job_id!r}): duplicate dataset key")
                continue
            seen.add(key)

            try:
                with db.begin_nested():
                    outcome = upsert_job(db, record)
            except (DataError, IntegrityError) as exc:
                sqlstate = getattr(exc.orig, "sqlstate", None) or "unknown"
                errors.append(
                    f"Record {number} ({record.source_job_id!r}): PostgreSQL rejected it "
                    f"(SQLSTATE {sqlstate})"
                )
            else:
                counts[outcome] += 1

    return IngestionReport(counts["inserted"], counts["updated"], counts["unchanged"], errors)


def main() -> int:
    parser = argparse.ArgumentParser(description="Load synthetic RoleLens job listings.")
    parser.add_argument("--input", type=Path, default=DEFAULT_DATASET, help="JSON dataset path")
    args = parser.parse_args()

    try:
        records = load_dataset(args.input)
    except (OSError, ValueError) as exc:
        print(f"Could not load the dataset: {exc}", file=sys.stderr)
        return 1

    try:
        with Session(get_engine()) as db:
            report = ingest_records(db, records)
    except (SettingsError, ValidationError):
        print("Database configuration is invalid or incomplete.", file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print("Database ingestion failed before a successful commit.", file=sys.stderr)
        return 1

    for error in report.errors:
        print(error, file=sys.stderr)
    print(
        f"Inserted: {report.inserted} | Updated: {report.updated} | "
        f"Unchanged: {report.unchanged} | Failed: {report.failed}"
    )
    return int(report.failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
