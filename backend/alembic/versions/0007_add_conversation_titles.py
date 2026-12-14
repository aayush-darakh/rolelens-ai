"""Add candidate conversation titles and scoped assistant privileges."""

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("title", sa.Text(), server_default="New conversation", nullable=False))
    op.create_index("ix_conversations_account_id_created_at_id", "conversations", ["account_id", "created_at", "id"])
    op.execute((Path(__file__).resolve().parents[2] / "scripts" / "grant_candidate_assistant.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("""
        DROP POLICY IF EXISTS v2_assistant_profile_write ON public.user_profiles;
        DROP POLICY IF EXISTS v2_assistant_conversation_write ON public.conversations;
        DROP POLICY IF EXISTS v2_assistant_preference_events ON public.preference_events;
        DROP POLICY IF EXISTS v2_assistant_catalog ON public.jobs;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_checkpoint') THEN
                REVOKE SELECT, INSERT (account_id),
                    UPDATE (preferred_roles, candidate_skills, location_preferences, work_mode_preferences, constraints, updated_at)
                    ON public.user_profiles FROM rolelens_checkpoint;
                REVOKE SELECT, INSERT (id, account_id), UPDATE (title, updated_at), DELETE
                    ON public.conversations FROM rolelens_checkpoint;
                REVOKE SELECT (id), INSERT (user_profile_id, changed_field, previous_value, new_value, changed_at)
                    ON public.preference_events FROM rolelens_checkpoint;
                REVOKE SELECT ON public.jobs FROM rolelens_checkpoint;
            END IF;
        END $$;
    """)
    op.drop_index("ix_conversations_account_id_created_at_id", table_name="conversations")
    op.drop_column("conversations", "title")
