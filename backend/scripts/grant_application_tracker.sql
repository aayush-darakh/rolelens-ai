DO $$ BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'rolelens_candidate')
       AND EXISTS (SELECT FROM information_schema.columns WHERE table_schema = 'public'
                   AND table_name = 'job_applications' AND column_name = 'company') THEN
        GRANT INSERT (company, title, external_url, applied_on, deadline, next_event_on, notes),
              UPDATE (company, title, external_url, applied_on, deadline, next_event_on, notes), DELETE
              ON public.job_applications TO rolelens_candidate;
    END IF;
END $$;
