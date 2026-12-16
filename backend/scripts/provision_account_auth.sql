-- Run once as the migration owner after Alembic 0004 in the intended database.
\set ON_ERROR_STOP on
BEGIN;
CREATE ROLE rolelens_account_auth LOGIN NOINHERIT NOSUPERUSER NOCREATEROLE NOCREATEDB NOREPLICATION NOBYPASSRLS;
GRANT CONNECT ON DATABASE :"DBNAME" TO rolelens_account_auth;
GRANT USAGE ON SCHEMA public TO rolelens_account_auth;
GRANT SELECT (id, google_subject, role, status), INSERT (google_subject)
    ON public.user_accounts TO rolelens_account_auth;
GRANT SELECT, DELETE ON public.auth_sessions TO rolelens_account_auth;
GRANT INSERT (account_id, expires_at) ON public.auth_sessions TO rolelens_account_auth;
\ir grant_account_details.sql
COMMIT;
