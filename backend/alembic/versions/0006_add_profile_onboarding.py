"""Track completion of optional candidate onboarding."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("user_profiles", sa.Column("onboarding_completed_at", sa.DateTime(timezone=True)))
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_candidate') THEN
                GRANT UPDATE (onboarding_completed_at) ON public.user_profiles TO rolelens_candidate;
                GRANT INSERT (changed_at) ON public.preference_events TO rolelens_candidate;
                CREATE POLICY v2_candidate_catalog ON public.jobs FOR SELECT TO rolelens_candidate
                    USING ((SELECT rolelens_private.active_role('candidate')));
            END IF;
        END $$;
    """)


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS v2_candidate_catalog ON public.jobs")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_candidate') THEN
                REVOKE INSERT (changed_at) ON public.preference_events FROM rolelens_candidate;
            END IF;
        END $$;
    """)
    op.drop_column("user_profiles", "onboarding_completed_at")
