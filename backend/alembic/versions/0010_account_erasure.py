"""Add a recent sign-in check and transactional candidate erasure."""

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("auth_sessions", sa.Column("issued_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE public.auth_sessions SET issued_at = expires_at - interval '8 hours'")
    op.alter_column("auth_sessions", "issued_at", nullable=False, server_default=sa.text("now()"))
    op.execute("""
        CREATE FUNCTION rolelens_private.lock_checkpoint_account() RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            PERFORM 1 FROM public.user_accounts
            WHERE id = rolelens_private.account_id() AND role = 'candidate' AND status = 'active'
            FOR SHARE;
            RETURN FOUND;
        END;
        $$;

        CREATE FUNCTION rolelens_private.erase_candidate(request_session uuid) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE
            candidate uuid := rolelens_private.account_id();
            profile uuid;
            prefix text;
        BEGIN
            PERFORM 1 FROM public.user_accounts
            WHERE id = candidate AND role = 'candidate' AND status = 'active' FOR UPDATE;
            IF NOT FOUND THEN
                RETURN false;
            END IF;
            PERFORM 1 FROM public.auth_sessions
            WHERE id = request_session AND account_id = candidate AND expires_at > clock_timestamp()
                AND issued_at > clock_timestamp() - interval '10 minutes'
                AND issued_at <= clock_timestamp();
            IF NOT FOUND THEN
                RETURN false;
            END IF;

            SELECT id INTO profile FROM public.user_profiles WHERE account_id = candidate;
            IF profile IS NOT NULL THEN
                prefix := 'rolelens:' || profile::text || ':';
                IF to_regclass('rolelens_v2_checkpoints.checkpoints') IS NOT NULL THEN
                    DELETE FROM rolelens_v2_checkpoints.checkpoint_writes WHERE starts_with(thread_id, prefix);
                    DELETE FROM rolelens_v2_checkpoints.checkpoint_blobs WHERE starts_with(thread_id, prefix);
                    DELETE FROM rolelens_v2_checkpoints.checkpoints WHERE starts_with(thread_id, prefix);
                END IF;
                DELETE FROM public.preference_events WHERE user_profile_id = profile;
                DELETE FROM public.user_profiles WHERE id = profile;
            END IF;
            DELETE FROM public.conversations WHERE account_id = candidate;
            DELETE FROM public.saved_jobs WHERE account_id = candidate;
            DELETE FROM public.job_applications WHERE account_id = candidate;
            DELETE FROM public.auth_sessions WHERE account_id = candidate;
            UPDATE public.admin_audit_events SET actor_account_id = NULL WHERE actor_account_id = candidate;
            UPDATE public.admin_audit_events SET target_account_id = NULL WHERE target_account_id = candidate;
            DELETE FROM public.user_accounts WHERE id = candidate;
            RETURN true;
        END;
        $$;

        REVOKE ALL ON FUNCTION rolelens_private.lock_checkpoint_account(),
            rolelens_private.erase_candidate(uuid) FROM PUBLIC;
    """)
    op.execute((Path(__file__).resolve().parents[2] / "scripts" / "grant_account_erasure.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP FUNCTION rolelens_private.erase_candidate(uuid), rolelens_private.lock_checkpoint_account()")
    op.drop_column("auth_sessions", "issued_at")
