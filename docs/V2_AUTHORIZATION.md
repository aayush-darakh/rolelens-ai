# V2 authorization and user isolation

FastAPI resolves the opaque session ID against PostgreSQL and checks expiration, account status, and role on every protected call. Next.js extracts the ID from its verified Auth.js cookie and sends it from the server with the existing service credential. Requests cannot choose an account or role. The account page uses the protected access check. The guest continues to use the separate fixed-profile reader, and each candidate or admin probe requires its exact role.

Legacy local profile, recommendation, and agent routes are scoped to profiles without an account owner, including the fictional profile. Use the protected dependencies for routes that operate on candidate data.

| Database login | Access |
| --- | --- |
| `rolelens_candidate` | Read jobs and work only with owned profiles, preference history, saved jobs, applications, and conversation metadata. Ownership columns cannot be updated. Preference history is append-only. |
| `rolelens_admin_runtime` | Read administrative audit events with an active admin context. |
| `rolelens_checkpoint` | Read the owned profile and conversation IDs needed to map a thread, and read or write the matching thread in the private LangGraph schema. |
| `rolelens_admin_operator` | Execute the audited promotion function. Direct account updates are outside its grants. |
| `rolelens_account_auth` | Existing account registration and server session maintenance. |
| `rolelens_demo_reader` | Existing fictional profile and synthetic catalog policies. |

Use `Candidate`, `Administrator`, `CandidateDatabase` and `AdminDatabase` from `app.api.authorization` for later routes. For checkpoint work, call `owned_checkpoint` with the validated candidate's account ID and a conversation UUID. It derives the thread key from an owned conversation and profile. Keep the dependency's transaction open for the operation and leave commit and rollback to the dependency. PostgreSQL clears the transaction-local identity on completion. Private policies deny rows when the context is missing, invalid, or no longer authorized. These roles trust the backend to set the context, so keep their credentials server-side and use bound SQL parameters. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

## Isolated development setup

1. Apply `alembic upgrade head` through revision `0005` as the isolated database owner. Complete the Step 2 account-auth role setup if needed.
2. From `backend`, run `python -m scripts.initialize_v2_checkpoints` as the migration owner. This prepares a separate schema for owned threads. The local demo checkpoint schema remains separate.
3. In the owner `psql` session for that database, run `\i scripts/provision_authorization.sql` once. Use `\password` to set separate passwords for the four new roles. Set `ROLELENS_CANDIDATE_DB_PASSWORD`, `ROLELENS_ADMIN_DB_PASSWORD`, and `ROLELENS_CHECKPOINT_DB_PASSWORD` in the backend runtime. Keep the admin operator password in a private provisioning shell.
4. To promote an existing active Google account, set `ROLELENS_ADMIN_OPERATOR_DB_PASSWORD` in that shell and run one of:

   ```text
   python -m scripts.promote_admin --account-id <internal-uuid>
   python -m scripts.promote_admin --google-subject <verified-google-subject>
   ```

   The promotion function records the operator database login and target account, revokes the target's existing sessions, and requires a fresh sign-in. Disablement uses the account status during session checks. [PostgreSQL security-definer functions](https://www.postgresql.org/docs/current/sql-createfunction.html)

The runtime tests are opt-in with `ROLELENS_TEST_RBAC=1` on the disposable `rolelens-v2-rbac-qa` database service. They cover the candidate profile and recommendations as well as the authorization foundation. Run them with the release image's ONNX artifacts to exercise model inference during recommendation tests. Use upgrade and downgrade checks before provisioning. After provisioning, PostgreSQL blocks a downgrade of revision `0005` while its policies still depend on the functions, or while operator audit records remain. Preserve those records before planning a rollback.

## Candidate workspace

Apply revision `0006` in the isolated v2 database before running the candidate workspace. The migration grants the existing candidate login permission to record onboarding completion when that login has already been provisioned. New setups grant it through the provisioning script. No additional runtime identity or credentials are required.

Successful candidate sign-in opens `/account`. The first visit creates an empty owned profile and opens optional setup. Saving or skipping setup records completion. The candidate can edit preferences and mandatory eligibility filters and view preference history at `/account/profile`. The recommendation page uses the same hybrid search and ranking engine with the candidate's own profile. Guest routes continue to use their separate demo profile. When authentication is enabled, local guest profile edits and the local guest agent's preference mutation tool are disabled too. The legacy editable demo is available with authentication disabled in local development.
