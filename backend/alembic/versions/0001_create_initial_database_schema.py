"""Create the initial database schema.

Revision ID: 0001
Revises:
Create Date: 2026-11-20 15:46:10.436628
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | tuple[str, ...] | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "jobs",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_job_id", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("company", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.Text(), nullable=True),
        sa.Column("work_mode", sa.Text(), nullable=True),
        sa.Column("employment_type", sa.Text(), nullable=True),
        sa.Column(
            "required_skills", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "preferred_skills", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column("embedding", VECTOR(384), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(required_skills) = 'array'", name=op.f("ck_jobs_required_skills_is_array")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(preferred_skills) = 'array'", name=op.f("ck_jobs_preferred_skills_is_array")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jobs")),
        sa.UniqueConstraint("source", "source_job_id", name=op.f("uq_jobs_source_source_job_id")),
    )
    op.create_table(
        "user_profiles",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column(
            "preferred_roles", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "candidate_skills", postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "location_preferences",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "work_mode_preferences",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "constraints", postgresql.JSONB(), server_default=sa.text("'{}'::jsonb"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "jsonb_typeof(preferred_roles) = 'array'",
            name=op.f("ck_user_profiles_preferred_roles_is_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(candidate_skills) = 'array'",
            name=op.f("ck_user_profiles_candidate_skills_is_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(location_preferences) = 'array'",
            name=op.f("ck_user_profiles_location_preferences_is_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(work_mode_preferences) = 'array'",
            name=op.f("ck_user_profiles_work_mode_preferences_is_array"),
        ),
        sa.CheckConstraint(
            "jsonb_typeof(constraints) = 'object'",
            name=op.f("ck_user_profiles_constraints_is_object"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_profiles")),
    )
    op.create_table(
        "preference_events",
        sa.Column("id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("user_profile_id", sa.Uuid(), nullable=False),
        sa.Column("changed_field", sa.Text(), nullable=False),
        sa.Column("previous_value", postgresql.JSONB(), nullable=False),
        sa.Column("new_value", postgresql.JSONB(), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_profile_id"],
            ["user_profiles.id"],
            name=op.f("fk_preference_events_user_profile_id_user_profiles"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preference_events")),
    )
    op.create_index(
        "ix_preference_events_user_profile_id_changed_at",
        "preference_events",
        ["user_profile_id", "changed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_preference_events_user_profile_id_changed_at", table_name="preference_events"
    )
    op.drop_table("preference_events")
    op.drop_table("user_profiles")
    op.drop_table("jobs")
