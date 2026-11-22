"""Add a weighted full-text vector and an active-job GIN index."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str = "0001"
branch_labels = None
depends_on = None

JOB_SEARCH_VECTOR = """
    setweight(to_tsvector('pg_catalog.english', title), 'A') ||
    setweight(to_tsvector('pg_catalog.english', required_skills), 'B') ||
    setweight(to_tsvector('pg_catalog.english', preferred_skills), 'C') ||
    setweight(to_tsvector('pg_catalog.english', description), 'D')
"""


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(JOB_SEARCH_VECTOR, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_jobs_active_search_vector",
        "jobs",
        ["search_vector"],
        postgresql_using="gin",
        postgresql_where=sa.text("is_active IS TRUE"),
    )


def downgrade() -> None:
    op.drop_index("ix_jobs_active_search_vector", table_name="jobs")
    op.drop_column("jobs", "search_vector")
