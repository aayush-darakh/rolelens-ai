"""Support external opportunities and candidate application details."""

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

TABLE = "job_applications"
STATUS = "ck_job_applications_valid_status"
EXTERNAL = "ck_job_applications_external_details"
OLD_STATUSES = "'planned','applied','interviewing','offer','accepted','rejected','withdrawn'"
FIELDS = ("company", "title", "external_url", "applied_on", "deadline", "next_event_on", "notes")


def upgrade() -> None:
    for name in FIELDS:
        op.add_column(TABLE, sa.Column(name, sa.Date() if name in {"applied_on", "deadline", "next_event_on"} else sa.Text()))
    op.execute("""
        UPDATE public.job_applications AS application SET company = job.company, title = job.title
        FROM public.jobs AS job WHERE application.job_id = job.id
    """)
    op.alter_column(TABLE, "job_id", nullable=True)
    op.create_check_constraint(op.f(EXTERNAL), TABLE,
                               "job_id IS NOT NULL OR (company IS NOT NULL AND title IS NOT NULL AND btrim(company) <> '' AND btrim(title) <> '')")
    op.drop_constraint(op.f(STATUS), TABLE, type_="check")
    op.create_check_constraint(op.f(STATUS), TABLE, f"status IN ({OLD_STATUSES},'assessment')")
    op.execute((Path(__file__).resolve().parents[2] / "scripts" / "grant_application_tracker.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    # Refuse to discard external records or silently change assessment statuses.
    op.alter_column(TABLE, "job_id", nullable=False)
    op.drop_constraint(op.f(STATUS), TABLE, type_="check")
    op.create_check_constraint(op.f(STATUS), TABLE, f"status IN ({OLD_STATUSES})")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_candidate') THEN
                REVOKE DELETE ON public.job_applications FROM rolelens_candidate;
            END IF;
        END $$;
    """)
    op.drop_constraint(op.f(EXTERNAL), TABLE, type_="check")
    for name in reversed(FIELDS):
        op.drop_column(TABLE, name)
