REVOKE CREATE, CONNECT, TEMPORARY ON DATABASE rolelens_demo FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE rolelens_demo TO rolelens_demo_reader;
GRANT USAGE ON SCHEMA public TO rolelens_demo_reader;
GRANT SELECT ON public.jobs, public.user_profiles TO rolelens_demo_reader;
ALTER ROLE rolelens_demo_reader IN DATABASE rolelens_demo SET default_transaction_read_only = on;
ALTER ROLE rolelens_demo_reader IN DATABASE rolelens_demo SET statement_timeout = '5s';
ALTER TABLE public.jobs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;
CREATE POLICY demo_jobs ON public.jobs FOR SELECT TO rolelens_demo_reader
    USING (source = 'rolelens-synthetic');
