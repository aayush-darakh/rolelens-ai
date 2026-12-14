-- Run after Alembic 0005 and initialize_v2_checkpoints in the intended database.
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE rolelens_candidate LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
CREATE ROLE rolelens_admin_runtime LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
CREATE ROLE rolelens_checkpoint LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
CREATE ROLE rolelens_admin_operator LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
REVOKE CREATE, TEMPORARY ON DATABASE :"DBNAME" FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE :"DBNAME" TO rolelens_candidate, rolelens_admin_runtime, rolelens_checkpoint, rolelens_admin_operator;
GRANT USAGE ON SCHEMA public TO rolelens_candidate, rolelens_admin_runtime, rolelens_checkpoint;
GRANT USAGE ON SCHEMA rolelens_private TO rolelens_candidate, rolelens_admin_runtime, rolelens_checkpoint, rolelens_admin_operator;
GRANT EXECUTE ON FUNCTION rolelens_private.account_id(), rolelens_private.active_role(text)
    TO rolelens_candidate, rolelens_admin_runtime, rolelens_checkpoint;
GRANT EXECUTE ON FUNCTION rolelens_private.promote_admin(uuid, text) TO rolelens_admin_operator;

GRANT SELECT ON public.jobs, public.user_profiles, public.preference_events,
    public.saved_jobs, public.job_applications, public.conversations TO rolelens_candidate;
GRANT INSERT (account_id, preferred_roles, candidate_skills, location_preferences, work_mode_preferences, constraints)
    ON public.user_profiles TO rolelens_candidate;
GRANT UPDATE (preferred_roles, candidate_skills, location_preferences, work_mode_preferences, constraints, updated_at)
    ON public.user_profiles TO rolelens_candidate;
GRANT INSERT (user_profile_id, changed_field, previous_value, new_value) ON public.preference_events TO rolelens_candidate;
DO $$ BEGIN
    IF EXISTS (SELECT FROM information_schema.columns WHERE table_schema = 'public'
               AND table_name = 'user_profiles' AND column_name = 'onboarding_completed_at') THEN
        GRANT UPDATE (onboarding_completed_at) ON public.user_profiles TO rolelens_candidate;
        GRANT INSERT (changed_at) ON public.preference_events TO rolelens_candidate;
        CREATE POLICY v2_candidate_catalog ON public.jobs FOR SELECT TO rolelens_candidate
            USING ((SELECT rolelens_private.active_role('candidate')));
    END IF;
END $$;
GRANT INSERT (account_id, job_id), DELETE ON public.saved_jobs TO rolelens_candidate;
GRANT INSERT (account_id, job_id, status), UPDATE (status, updated_at) ON public.job_applications TO rolelens_candidate;
GRANT INSERT (id, account_id), UPDATE (updated_at) ON public.conversations TO rolelens_candidate;

DO $$
DECLARE
    owned_table text;
    owned_scope constant text := 'account_id = (SELECT rolelens_private.account_id())
        AND (SELECT rolelens_private.active_role(''candidate''))';
BEGIN
    FOREACH owned_table IN ARRAY ARRAY['user_profiles', 'saved_jobs', 'job_applications', 'conversations']
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', owned_table);
        EXECUTE format('CREATE POLICY v2_candidate_scope ON public.%I FOR ALL TO rolelens_candidate
            USING (%s) WITH CHECK (%s)', owned_table, owned_scope, owned_scope);
    END LOOP;
END
$$;

ALTER TABLE public.preference_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY v2_preference_scope ON public.preference_events FOR ALL TO rolelens_candidate
    USING (EXISTS (SELECT FROM public.user_profiles WHERE id = user_profile_id))
    WITH CHECK (EXISTS (SELECT FROM public.user_profiles WHERE id = user_profile_id));

GRANT SELECT ON public.admin_audit_events TO rolelens_admin_runtime;
ALTER TABLE public.admin_audit_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY v2_admin_audit ON public.admin_audit_events FOR SELECT TO rolelens_admin_runtime
    USING ((SELECT rolelens_private.active_role('admin')));

GRANT SELECT (id, account_id) ON public.user_profiles, public.conversations TO rolelens_checkpoint;
CREATE POLICY v2_checkpoint_profiles ON public.user_profiles FOR SELECT TO rolelens_checkpoint
    USING (account_id = (SELECT rolelens_private.account_id())
           AND (SELECT rolelens_private.active_role('candidate')));
CREATE POLICY v2_checkpoint_conversations ON public.conversations FOR SELECT TO rolelens_checkpoint
    USING (account_id = (SELECT rolelens_private.account_id())
           AND (SELECT rolelens_private.active_role('candidate')));
GRANT USAGE ON SCHEMA rolelens_v2_checkpoints TO rolelens_checkpoint;
DO $$
DECLARE
    checkpoint_table text;
    thread_scope constant text := 'EXISTS (
        SELECT FROM public.conversations c JOIN public.user_profiles p USING (account_id)
        WHERE thread_id = ''rolelens:'' || p.id::text || '':'' || c.id::text
    )';
BEGIN
    FOREACH checkpoint_table IN ARRAY ARRAY['checkpoints', 'checkpoint_blobs', 'checkpoint_writes']
    LOOP
        EXECUTE format('GRANT SELECT, INSERT, UPDATE, DELETE ON rolelens_v2_checkpoints.%I TO rolelens_checkpoint', checkpoint_table);
        EXECUTE format('ALTER TABLE rolelens_v2_checkpoints.%I ENABLE ROW LEVEL SECURITY', checkpoint_table);
        EXECUTE format('CREATE POLICY v2_thread_scope ON rolelens_v2_checkpoints.%I FOR ALL TO rolelens_checkpoint
            USING (%s) WITH CHECK (%s)', checkpoint_table, thread_scope, thread_scope);
    END LOOP;
END
$$;
\ir grant_candidate_assistant.sql
\ir grant_application_tracker.sql
\ir grant_admin_dashboard.sql
\ir grant_account_erasure.sql
COMMIT;
