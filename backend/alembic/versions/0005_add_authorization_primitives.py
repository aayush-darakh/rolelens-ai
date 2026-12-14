"""Add transaction identity and restricted administrator provisioning."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("admin_audit_events", "actor_account_id", nullable=True)
    op.execute("CREATE SCHEMA rolelens_private")
    op.execute("""
        CREATE FUNCTION rolelens_private.account_id() RETURNS uuid
        LANGUAGE sql STABLE SET search_path = pg_catalog, pg_temp AS $$
            SELECT CASE WHEN value ~* '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
                THEN value::uuid END
            FROM (SELECT current_setting('rolelens.account_id', true)) AS context(value);
        $$;
        CREATE FUNCTION rolelens_private.active_role(expected text) RETURNS boolean
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
            SELECT EXISTS (
                SELECT FROM public.user_accounts
                WHERE id = rolelens_private.account_id() AND status = 'active' AND role = expected
            );
        $$;
        CREATE FUNCTION rolelens_private.promote_admin(target_id uuid, target_subject text) RETURNS uuid
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE promoted_id uuid;
        BEGIN
            IF (target_id IS NULL) = (target_subject IS NULL) THEN
                RAISE EXCEPTION 'Provide exactly one account identifier' USING ERRCODE = '22023';
            END IF;
            UPDATE public.user_accounts
            SET role = 'admin', updated_at = now()
            WHERE status = 'active' AND role = 'candidate'
              AND ((target_id IS NOT NULL AND id = target_id)
                OR (target_subject IS NOT NULL AND google_subject = target_subject))
            RETURNING id INTO promoted_id;
            IF promoted_id IS NOT NULL THEN
                DELETE FROM public.auth_sessions WHERE account_id = promoted_id;
                INSERT INTO public.admin_audit_events (target_account_id, action, details)
                VALUES (promoted_id, 'account.promote_admin', jsonb_build_object('database_operator', session_user));
            END IF;
            RETURN promoted_id;
        END;
        $$;
        REVOKE ALL ON SCHEMA rolelens_private FROM PUBLIC;
        REVOKE ALL ON ALL FUNCTIONS IN SCHEMA rolelens_private FROM PUBLIC;
    """)


def downgrade() -> None:
    # Once provisioned, RLS policies depend on these functions. PostgreSQL
    # rejects the drop until the operator removes those policies explicitly.
    op.execute("DROP FUNCTION rolelens_private.promote_admin(uuid, text)")
    op.execute("DROP FUNCTION rolelens_private.active_role(text)")
    op.execute("DROP FUNCTION rolelens_private.account_id()")
    op.execute("DROP SCHEMA rolelens_private")
    # Refuse a downgrade that would erase or misattribute operator audit events.
    op.alter_column("admin_audit_events", "actor_account_id", nullable=False)
