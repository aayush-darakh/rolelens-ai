# V2 authorization and user isolation

FastAPI resolves the opaque session ID against PostgreSQL and checks expiration, account status, and role on every protected call. Next.js extracts the ID from its verified Auth.js cookie and sends it from the server with the existing service credential. Requests cannot choose an account or role. The account page uses the protected access check. The guest continues to use the separate fixed-profile reader, and each candidate or admin probe requires its exact role.

Legacy local profile, recommendation, and agent routes are scoped to profiles without an account owner, including the fictional profile. Use the protected dependencies for routes that operate on candidate data.

| Database login | Access |
| --- | --- |
| `rolelens_candidate` | Read jobs and work only with owned profiles, preference history, saved jobs, applications, and conversation metadata. Ownership columns cannot be updated. Preference history is append-only. |
| `rolelens_admin_runtime` | Read audit metadata, run scoped candidate and aggregate operations, and manage catalog jobs with an active admin context. |
| `rolelens_checkpoint` | Operate on the candidate's owned conversation and checkpoint, read the catalog, edit the owned profile's preference fields, and insert preference events. |
| `rolelens_admin_operator` | Execute the audited promotion function. Direct account updates are outside its grants. |
| `rolelens_account_auth` | Existing account registration and server session maintenance. |
| `rolelens_demo_reader` | Existing fictional profile and synthetic catalog policies. |

Use `Candidate`, `Administrator`, `CandidateDatabase` and `AdminDatabase` from `app.api.authorization` for later routes. For checkpoint work, call `owned_checkpoint` with the validated candidate's account ID and a conversation UUID. It derives the thread key from an owned conversation and profile. Keep the dependency's transaction open for the operation and leave commit and rollback to the dependency. PostgreSQL clears the transaction-local identity on completion. Private policies deny rows when the context is missing, invalid, or no longer authorized. These roles trust the backend to set the context, so keep their credentials server-side and use bound SQL parameters. [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

## Isolated development setup

1. Apply `alembic upgrade head` through revision `0010` as the isolated database owner. Complete the [account-auth role setup](V2_AUTH.md#isolated-local-setup) if needed.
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

## Candidate assistant

Apply revision `0007` on the isolated database and use the existing `ROLELENS_CHECKPOINT_DB_PASSWORD` and Groq settings. The migration grants the assistant access to the owned profile and conversation operations it needs on an already provisioned database. Fresh installations load the same grants from `scripts/provision_authorization.sql`. Account identity and role fields stay outside these grants.

The candidate's Career Assistant keeps messages in the private LangGraph checkpoint schema and lists saved conversations in pages of 20. It retrieves up to 20 messages at a time and saves up to 40 turns in each conversation. A transaction-level advisory lock serializes replies, renames, and deletion for each conversation. Final checkpoint writes, conversation metadata, and any authorized profile changes and preference events commit together. Deletion removes the checkpoint, blobs, and pending writes in the same transaction as the conversation row.

Candidates send up to 500 characters per message. The model sees at most five recent visible messages, up to 500 characters and five prior job references per message, and receives one tool round per turn. The Groq client uses a 12-second timeout and zero retries. The frontend uses a 30-second backend timeout for AI chat. Guided Mode uses the existing deterministic services and remains available during provider outages and rate limits.

One process admits one inference at a time and shares four requests per rolling minute and 60 per rolling day between the guest and candidate assistants. A candidate can use up to two requests per minute and 12 per day. These in-memory counters reset on process restart and apply per worker. Run one backend worker for the shared deployment budget. Groq applies its own organization-wide quotas, including token limits. [Groq Free Plan limits](https://console.groq.com/docs/rate-limits)

## Saved jobs

Candidate recommendation cards and the candidate assistant can bookmark listings. Saved Jobs uses the existing composite key and candidate row policy. The server checks active status and the candidate's mandatory eligibility filters when accepting a new bookmark. Previously saved listings stay visible even after deactivation or a change in preferences. The Saved Jobs page shows inactive and synthetic labels, current required-skill matches, and removal controls. Pagination is scoped to the signed-in candidate. No schema upgrade or extra database permissions are required.

## Application tracker

Revision `0008` extends the existing applications table. It backfills company and title for existing catalog records and adds external opportunities, assessment status, dates, URLs, and notes. The candidate role retains its account row policy and gains column-specific write access and permission to remove its own records. Tracking from a catalog card reuses the existing record for that account and job. Bookmarking and tracking use independent records. The tracker stores external URLs without fetching them or submitting applications.

Rollback is intended for disposable data or a reviewed restoration plan. PostgreSQL refuses rollback while external records or assessment statuses exist, and a supported rollback drops the newly added detail fields.

## Administrator workspace

Revision `0009` enables the catalog row policies and adds PostgreSQL functions for aggregate totals, limited candidate listings, and candidate status changes. The functions use a fixed search path, check the active administrator context, and expose only their defined operations. Candidate Accounts lists the internal UUID, status, and registration date. Disabling and reactivating revoke prior sessions. A session-issuance trigger checks account status under a row lock, so a concurrent sign-in cannot restore a revoked session. [PostgreSQL function security](https://www.postgresql.org/docs/current/sql-createfunction.html) · [PostgreSQL row locks](https://www.postgresql.org/docs/current/explicit-locking.html)

Catalog operations use column grants and write audit events in the same transaction. Searchable content edits clear the stored vector. Generate embedding uses one prepared ONNX document at a time and holds a row lock while replacing the vector. The overview shows counts of accepted turns in the current backend process. Provider quota data is unavailable in this view.

Downgrade removes the administration grants, policies, functions, and triggers while retaining catalog row security and existing audit events.

## Privacy and account deletion

Candidates open **Privacy settings** from the account menu. Erasure requires the exact confirmation phrase and an active session issued in the previous 10 minutes following verified Google sign-in. The candidate login can execute one narrowly scoped function. PostgreSQL checks the active role, account context and supplied session again under an account row lock. Checkpoint operations take a matching share lock, so erasure and conversation writes serialize.

The same transaction removes the account, sessions, profile and preference history, bookmarks, application records, and conversations including LangGraph checkpoints, blobs, and pending writes. It preserves the shared catalog and keeps administrative audit events with references to the deleted candidate cleared. Old session cookies cannot authorize requests after deletion. Revision `0010` adds the session issuance timestamp and function grants. It backfills existing sessions from their eight-hour expiration and does not extend them. The [deployment guide](DEPLOYMENT.md#roll-back) describes backup handling after erasure.
