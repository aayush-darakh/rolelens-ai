from uuid import UUID

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    CheckConstraint,
    Computed,
    Index,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.ext.mutable import MutableList
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

# Use the built-in configuration name as PostgreSQL reflects it for Alembic.
JOB_SEARCH_VECTOR = """
    setweight(to_tsvector('english'::regconfig, title), 'A') ||
    setweight(to_tsvector('english'::regconfig, required_skills), 'B') ||
    setweight(to_tsvector('english'::regconfig, preferred_skills), 'C') ||
    setweight(to_tsvector('english'::regconfig, description), 'D')
"""


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source", "source_job_id"),
        CheckConstraint(
            "jsonb_typeof(required_skills) = 'array'", name="required_skills_is_array"
        ),
        CheckConstraint(
            "jsonb_typeof(preferred_skills) = 'array'", name="preferred_skills_is_array"
        ),
        Index(
            "ix_jobs_active_search_vector",
            "search_vector",
            postgresql_using="gin",
            postgresql_where=text("is_active IS TRUE"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid, primary_key=True, server_default=func.gen_random_uuid()
    )
    source: Mapped[str] = mapped_column(Text)
    source_job_id: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    company: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(Text)
    work_mode: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[str | None] = mapped_column(Text)
    required_skills: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSONB), server_default=text("'[]'::jsonb")
    )
    preferred_skills: Mapped[list[str]] = mapped_column(
        MutableList.as_mutable(JSONB), server_default=text("'[]'::jsonb")
    )
    embedding: Mapped[list[float] | None] = mapped_column(VECTOR(384))
    is_active: Mapped[bool] = mapped_column(server_default=true())
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(JOB_SEARCH_VECTOR, persisted=True), deferred=True
    )
