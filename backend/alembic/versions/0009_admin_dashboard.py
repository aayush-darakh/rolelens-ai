"""Add scoped administrator aggregates, account controls, and catalog auditing."""

from pathlib import Path

from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE public.jobs ENABLE ROW LEVEL SECURITY;

        CREATE FUNCTION rolelens_private.admin_totals() RETURNS jsonb
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
            SELECT CASE WHEN rolelens_private.active_role('admin') THEN (
                SELECT jsonb_build_object(
                    'accounts', (SELECT count(*) FROM public.user_accounts),
                    'active_candidates', (SELECT count(*) FROM public.user_accounts WHERE role = 'candidate' AND status = 'active'),
                    'disabled_candidates', (SELECT count(*) FROM public.user_accounts WHERE role = 'candidate' AND status = 'disabled'),
                    'jobs', (SELECT count(*) FROM public.jobs),
                    'active_jobs', (SELECT count(*) FROM public.jobs WHERE is_active),
                    'inactive_jobs', (SELECT count(*) FROM public.jobs WHERE NOT is_active),
                    'saved_jobs', (SELECT count(*) FROM public.saved_jobs),
                    'applications', (SELECT count(*) FROM public.job_applications)
                )
            ) END;
        $$;

        CREATE FUNCTION rolelens_private.admin_candidates(query text, filter_status text, start_at integer)
        RETURNS TABLE (id uuid, status text, created_at timestamptz)
        LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
            SELECT account.id, account.status, account.created_at
            FROM public.user_accounts AS account
            WHERE rolelens_private.active_role('admin') AND account.role = 'candidate'
                AND (filter_status IS NULL OR account.status = filter_status)
                AND strpos(account.id::text, lower(left(query, 36))) > 0
            ORDER BY account.created_at DESC, account.id
            LIMIT 21 OFFSET least(greatest(start_at, 0), 200000);
        $$;

        CREATE FUNCTION rolelens_private.admin_candidate_status(target_id uuid, desired text) RETURNS boolean
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE existing text;
        BEGIN
            IF NOT rolelens_private.active_role('admin') OR desired IS NULL OR desired NOT IN ('active','disabled') THEN
                RETURN false;
            END IF;
            SELECT status INTO existing FROM public.user_accounts
            WHERE id = target_id AND role = 'candidate' FOR NO KEY UPDATE;
            IF NOT FOUND THEN
                RETURN false;
            END IF;
            IF existing <> desired THEN
                UPDATE public.user_accounts SET status = desired, updated_at = clock_timestamp() WHERE id = target_id;
                DELETE FROM public.auth_sessions WHERE account_id = target_id;
                INSERT INTO public.admin_audit_events (actor_account_id, target_account_id, action)
                VALUES (rolelens_private.account_id(), target_id,
                        CASE WHEN desired = 'disabled' THEN 'account.disable' ELSE 'account.reactivate' END);
            END IF;
            RETURN true;
        END;
        $$;

        CREATE FUNCTION rolelens_private.guard_session_issue() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        BEGIN
            IF session_user = 'rolelens_account_auth' THEN
                PERFORM 1 FROM public.user_accounts
                WHERE id = NEW.account_id AND status = 'active' FOR SHARE;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Account unavailable' USING ERRCODE = 'RL001';
                END IF;
            END IF;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER guard_session_issue BEFORE INSERT ON public.auth_sessions
            FOR EACH ROW EXECUTE FUNCTION rolelens_private.guard_session_issue();

        CREATE FUNCTION rolelens_private.audit_admin_job() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
        DECLARE
            actor uuid := rolelens_private.account_id();
            target jsonb := jsonb_build_object('job_id', NEW.id);
        BEGIN
            IF session_user <> 'rolelens_admin_runtime' THEN
                RETURN NEW;
            END IF;
            IF NOT rolelens_private.active_role('admin') THEN
                RAISE EXCEPTION 'Forbidden' USING ERRCODE = '42501';
            END IF;
            IF TG_OP = 'INSERT' THEN
                INSERT INTO public.admin_audit_events (actor_account_id, action, details) VALUES (actor, 'job.create', target);
                RETURN NEW;
            END IF;
            IF (NEW.title, NEW.description, NEW.required_skills, NEW.preferred_skills)
                IS DISTINCT FROM (OLD.title, OLD.description, OLD.required_skills, OLD.preferred_skills) THEN
                NEW.embedding := NULL;
            END IF;
            IF (NEW.source, NEW.source_job_id, NEW.title, NEW.company, NEW.description, NEW.location, NEW.work_mode,
                NEW.employment_type, NEW.required_skills, NEW.preferred_skills)
                IS DISTINCT FROM (OLD.source, OLD.source_job_id, OLD.title, OLD.company, OLD.description, OLD.location,
                OLD.work_mode, OLD.employment_type, OLD.required_skills, OLD.preferred_skills) THEN
                INSERT INTO public.admin_audit_events (actor_account_id, action, details) VALUES (actor, 'job.edit', target);
            END IF;
            IF NEW.is_active IS DISTINCT FROM OLD.is_active THEN
                INSERT INTO public.admin_audit_events (actor_account_id, action, details)
                VALUES (actor, CASE WHEN NEW.is_active THEN 'job.activate' ELSE 'job.deactivate' END, target);
            END IF;
            IF NEW.embedding IS NOT NULL AND NEW.embedding::text IS DISTINCT FROM OLD.embedding::text THEN
                IF abs(public.vector_norm(NEW.embedding) - 1) > 0.00001 THEN
                    RAISE EXCEPTION 'Invalid embedding norm' USING ERRCODE = '23514';
                END IF;
                INSERT INTO public.admin_audit_events (actor_account_id, action, details)
                VALUES (actor, 'job.embed', target);
            END IF;
            RETURN NEW;
        END;
        $$;
        CREATE TRIGGER audit_admin_job BEFORE INSERT OR UPDATE ON public.jobs
            FOR EACH ROW EXECUTE FUNCTION rolelens_private.audit_admin_job();

        REVOKE ALL ON FUNCTION rolelens_private.admin_totals(), rolelens_private.admin_candidates(text,text,integer),
            rolelens_private.admin_candidate_status(uuid,text), rolelens_private.guard_session_issue(),
            rolelens_private.audit_admin_job() FROM PUBLIC;
    """)
    op.execute((Path(__file__).resolve().parents[2] / "scripts" / "grant_admin_dashboard.sql").read_text(encoding="utf-8"))


def downgrade() -> None:
    op.execute("""
        DROP TRIGGER audit_admin_job ON public.jobs;
        DROP TRIGGER guard_session_issue ON public.auth_sessions;
        DROP FUNCTION rolelens_private.audit_admin_job();
        DROP FUNCTION rolelens_private.guard_session_issue();
        DROP FUNCTION rolelens_private.admin_candidate_status(uuid,text);
        DROP FUNCTION rolelens_private.admin_candidates(text,text,integer);
        DROP FUNCTION rolelens_private.admin_totals();
        DROP POLICY IF EXISTS v2_admin_catalog ON public.jobs;
        DO $$ BEGIN
            IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_admin_runtime') THEN
                REVOKE SELECT, INSERT (source, source_job_id, title, company, description, location, work_mode,
                    employment_type, required_skills, preferred_skills, is_active),
                    UPDATE (source, source_job_id, title, company, description, location, work_mode,
                    employment_type, required_skills, preferred_skills, is_active, updated_at, embedding)
                    ON public.jobs FROM rolelens_admin_runtime;
            END IF;
        END $$;
    """)
