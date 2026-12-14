DO $$ BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_admin_runtime')
       AND to_regprocedure('rolelens_private.admin_totals()') IS NOT NULL THEN
        GRANT EXECUTE ON FUNCTION rolelens_private.admin_totals(),
            rolelens_private.admin_candidates(text, text, integer),
            rolelens_private.admin_candidate_status(uuid, text) TO rolelens_admin_runtime;
        GRANT SELECT, INSERT (source, source_job_id, title, company, description, location, work_mode,
            employment_type, required_skills, preferred_skills, is_active),
            UPDATE (source, source_job_id, title, company, description, location, work_mode,
            employment_type, required_skills, preferred_skills, is_active, updated_at, embedding)
            ON public.jobs TO rolelens_admin_runtime;
        IF NOT EXISTS (SELECT FROM pg_policies WHERE schemaname = 'public' AND tablename = 'jobs'
                       AND policyname = 'v2_admin_catalog') THEN
            CREATE POLICY v2_admin_catalog ON public.jobs FOR ALL TO rolelens_admin_runtime
                USING ((SELECT rolelens_private.active_role('admin')))
                WITH CHECK ((SELECT rolelens_private.active_role('admin')));
        END IF;
    END IF;
END $$;
