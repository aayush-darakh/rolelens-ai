"""Store optional personal details separately from sign-in identity."""

from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "account_details",
        sa.Column("account_id", sa.Uuid(), primary_key=True),
        sa.Column("first_name", sa.String(80), nullable=True),
        sa.Column("surname", sa.String(80), nullable=True),
        sa.Column("birthdate", sa.Date(), nullable=True),
        sa.ForeignKeyConstraint(["account_id"], ["user_accounts.id"], ondelete="CASCADE"),
    )
    op.execute("""
        CREATE FUNCTION rolelens_private.read_account_details(request_session uuid)
        RETURNS TABLE (registered_at timestamptz, has_details boolean, first_name text, surname text, birthdate date)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
            SELECT a.created_at, d.account_id IS NOT NULL, d.first_name::text, d.surname::text, d.birthdate
            FROM public.auth_sessions s
            JOIN public.user_accounts a ON a.id = s.account_id
            LEFT JOIN public.account_details d ON d.account_id = a.id
            WHERE s.id = request_session AND s.expires_at > statement_timestamp()
                AND a.status = 'active' AND a.role IN ('candidate', 'admin');
        $$;

        CREATE FUNCTION rolelens_private.write_account_details(
            request_session uuid, new_first_name text, new_surname text, new_birthdate date
        ) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE owner_id uuid;
        BEGIN
            SELECT a.id INTO owner_id FROM public.user_accounts a
            WHERE a.id = (SELECT s.account_id FROM public.auth_sessions s WHERE s.id = request_session)
                AND a.status = 'active' AND a.role IN ('candidate', 'admin')
            FOR SHARE;
            IF NOT FOUND THEN RETURN false; END IF;

            PERFORM 1 FROM public.auth_sessions
            WHERE id = request_session AND account_id = owner_id AND expires_at > clock_timestamp()
            FOR SHARE;
            IF NOT FOUND THEN RETURN false; END IF;

            IF new_birthdate > (clock_timestamp() AT TIME ZONE 'UTC')::date
                OR new_birthdate < DATE '0001-01-01'
                OR new_first_name ~ '[[:cntrl:]]' OR new_surname ~ '[[:cntrl:]]' THEN
                RAISE EXCEPTION 'Invalid personal details' USING ERRCODE = '22023';
            END IF;

            INSERT INTO public.account_details(account_id, first_name, surname, birthdate)
            VALUES (owner_id, nullif(btrim(new_first_name), ''), nullif(btrim(new_surname), ''), new_birthdate)
            ON CONFLICT (account_id) DO UPDATE
                SET first_name = EXCLUDED.first_name, surname = EXCLUDED.surname, birthdate = EXCLUDED.birthdate;
            RETURN true;
        END;
        $$;

        REVOKE ALL ON TABLE public.account_details FROM PUBLIC;
        REVOKE ALL ON FUNCTION rolelens_private.read_account_details(uuid),
            rolelens_private.write_account_details(uuid, text, text, date) FROM PUBLIC;
    """)
    op.execute((Path(__file__).resolve().parents[2] / "scripts" / "grant_account_details.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("DROP FUNCTION rolelens_private.read_account_details(uuid), "
               "rolelens_private.write_account_details(uuid, text, text, date)")
    op.drop_table("account_details")
