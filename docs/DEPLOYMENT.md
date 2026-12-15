# Free-tier deployment

The [public portfolio site](https://rolelens-ai.vercel.app) runs v2 from `master`, with public Google registration and the original read-only guest workspace. The production database is at Alembic revision `0010`. The upgrade and rollback steps below document the v1-to-v2 cutover. The final section records the original v1 setup.

## Upgrade a v1 demo to v2

### 1. Back up Neon and rehearse restoration

Keep both services on the current deployment. Record the deployed Render commit and Vercel deployment so they can be restored independently. In Neon, record the production branch, location, and pre-migration timestamp. If available within the free plan, take a manual snapshot and verify it can be restored into a separate branch.

Take an encrypted, access-controlled logical backup outside Git. Use PostgreSQL 17 client tools and the direct Neon hostname. Point `PGSSLROOTCERT` at a trusted CA bundle on the operator workstation and set `PGSSLMODE=verify-full`. Use the password prompt in `pg_dump` and `pg_restore`, or an approved local PostgreSQL password store.

```powershell
pg_dump -h $directHost -U $owner -W -Fc -f $encryptedBackup rolelens_demo
pg_restore --list $encryptedBackup
pg_restore -h $restoreHost -U $restoreOwner -W -d rolelens_demo --no-owner --exit-on-error $encryptedBackup
```

The restore target must be a separate empty database. Create the v1 reader role in the target cluster before restoring policies or grants that name it. A database dump does not include cluster role definitions or passwords. A managed restore on the same Neon project can preserve role metadata. Verify the restored Alembic revision, job and embedding counts, the fictional profile UUID, and the reader's permissions. Store backups privately, with a defined expiration date. [Neon logical migration](https://neon.com/docs/import/migrate-from-postgres) · [Neon instant restore](https://neon.com/docs/introduction/branch-restore)

### 2. Apply the schema and provision restricted roles

Use the approved v2 checkout. In a private shell at `backend`, set `POSTGRES_HOST`, `POSTGRES_DB=rolelens_demo`, `POSTGRES_PORT=5432`, and the migration owner's `POSTGRES_USER` and `POSTGRES_PASSWORD`. Set `POSTGRES_SSLMODE=verify-full` and `POSTGRES_SSLROOTCERT=certifi` for Python, and keep `ROLELENS_PUBLIC_DEMO=0`. v1 is expected at revision `0002`. Stop and investigate any unexpected revision.

```powershell
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
.\.venv\Scripts\python.exe -m scripts.initialize_v2_checkpoints
psql -X -h $directHost -U $owner -d rolelens_demo -W -v ON_ERROR_STOP=1 -f scripts/provision_account_auth.sql
psql -X -h $directHost -U $owner -d rolelens_demo -W -v ON_ERROR_STOP=1 -f scripts/provision_authorization.sql
```

Check the exit status after each command. The expected v2 revision is `0010`. Run the role-creation scripts once per cluster, after checkpoint initialization. Use `psql`'s `\password` to set independent credentials for `rolelens_account_auth`, `rolelens_candidate`, `rolelens_checkpoint`, `rolelens_admin_runtime`, and `rolelens_admin_operator`. Keep the migration owner and admin-operator passwords out of both hosting services. Keep the existing demo reader password, UUID, and policy. Recheck the v1 website while it still uses its original application builds.

### 3. Create the Google OAuth client

In Google Cloud, configure Google Auth Platform branding with a support email, a contact email and the public privacy URL `https://rolelens-ai.vercel.app/privacy`. Use an external audience for personal Google accounts. While in Testing, add the two designated candidate test accounts and the administrator test account. Request only `openid` and `profile`. Create a **Web application** OAuth client. Complete the Google publishing requirements for the intended audience before opening registration. Use a separate client for localhost if practical. [Google Cloud setup](https://developers.google.com/workspace/guides/configure-oauth-consent) · [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect)

| Environment | Authorized JavaScript origin | Authorized redirect URI |
| --- | --- | --- |
| Production | `https://rolelens-ai.vercel.app` | `https://rolelens-ai.vercel.app/api/auth/callback/google` |
| Local | `http://localhost:3000` | `http://localhost:3000/api/auth/callback/google` |

Do not use changing preview URLs as production origins. Each callback must match its `AUTH_URL` exactly. A fresh OAuth sign-in is required to delete an account. The Google account chooser does not guarantee a new Google password prompt.

### 4. Deploy Render first, then Vercel

1. Keep Render Free on one Docker worker with manual deploys. Use **Deploys → Manual Deploy → Deploy a specific commit**, enter the approved v2 SHA, and deploy with `ROLELENS_AUTH_ENABLED=0`. Keep every existing v1 setting, including the dedicated reader and verified Neon TLS. Set the new secrets below. Test public health, guest recommendations, Guided Mode, and the expected 404 for direct data requests. [Render manual deploys](https://render.com/docs/deploys#manual-deploys)
2. On Vercel Hobby, keep the root directory `frontend`, the existing stable hostname, and all four existing v1 server-side environment variables. Use Node.js 26.x, the major version used for local verification, and install from the committed npm lockfile. Set `ROLELENS_AUTH_ENABLED=0` in the Production environment before deploying the approved v2 release through the production branch. Test the guest Overview, Recommendations, and Insights. Verify the public privacy URL before completing Google OAuth publishing. [Vercel builds](https://vercel.com/docs/builds) · [Vercel Node.js versions](https://vercel.com/docs/functions/runtimes/node-js/node-js-versions)
3. During an approved release window, enable `ROLELENS_AUTH_ENABLED=1` on Render and redeploy. Once healthy, enable it for the Vercel Production environment and redeploy. Production OAuth secrets belong only on Vercel. Never prefix these values with `NEXT_PUBLIC_`. Auth routes fail closed when required settings are invalid. A hosted backend URL must use HTTPS, the public origin and `AUTH_URL` must match, and the authentication and guest service tokens must differ. [Render manual deploys](https://render.com/docs/deploys#manual-deploys) · [Vercel environment variables](https://vercel.com/docs/environment-variables)

| Service | New production settings |
| --- | --- |
| Render | `ROLELENS_AUTH_ENABLED`; `ROLELENS_AUTH_SERVICE_TOKEN`; `ROLELENS_AUTH_DB_PASSWORD`; `ROLELENS_CANDIDATE_DB_PASSWORD`; `ROLELENS_CHECKPOINT_DB_PASSWORD`; `ROLELENS_ADMIN_DB_PASSWORD` |
| Vercel | `ROLELENS_AUTH_ENABLED`; `ROLELENS_AUTH_SERVICE_TOKEN` (same value as Render); `AUTH_URL=https://rolelens-ai.vercel.app`; `AUTH_GOOGLE_ID`; `AUTH_GOOGLE_SECRET`; `AUTH_SECRET` |

Generate the auth service token and `AUTH_SECRET` independently using at least 32 bytes of secure randomness. Keep the guest service token separate. Enter secrets via the hosting dashboards.

### 5. Promote and verify

Have the designated administrator sign in once, then obtain their internal account UUID or verified Google subject in the private operator workflow. In the private shell configured for verified Neon TLS, set `ROLELENS_ADMIN_OPERATOR_DB_PASSWORD` and run the following command. The operator must sign in again after promotion.

```powershell
.\.venv\Scripts\python.exe -m scripts.promote_admin --account-id <internal-uuid>
```

Use two separate browser profiles to verify real Google sign-in, sign-out and re-entry. Check each candidate's own profile, conversations, saved jobs, application tracker, and inaccessible peer records. Use a disposable candidate to exercise fresh sign-in, deletion and old-session rejection. Check that the administrator can edit and regenerate a synthetic job embedding and disable a disposable candidate, and that the resulting audit entries appear. Verify guest mode in a clean browser, signed-out access denials, wrong-origin rejection, and `Cache-Control: private, no-store` on private responses. Run a single approved Groq test with fictional content, then verify Guided Mode. Recheck from a browser after Render spins down. Compare hosted latency, memory and database connections against the local release measurements before opening sign-up.

### Roll back

If candidate access fails, disable Vercel authentication and redeploy first. Then disable Render authentication and redeploy. Restore the previous frontend deployment and backend commit if needed. Keep the migrated database in place when reverting app builds to preserve v2 candidate data. Verify the existing guest mode and record the incident.

For database corruption, freeze writes and restore into a separate Neon branch or database first. Verify data, privileges, and URLs before changing any live connections. A restore to before an erasure can recover deleted records. Isolate the restore and reconcile verified deletions before exposing it to the app. Revision `0003` cannot safely unwind owned records, `0005` can block downgrade through its dependent policies and audit history, and `0008` can block downgrade with external or assessment applications and loses added fields on downgrade. Revision `0010` removes the erasure functions and session issuance field on downgrade. It cannot recover erased records.

### Free-tier operating limits

Render Free has 512 MB RAM, 0.1 CPU, an inactivity spin-down after 15 minutes, and 750 free instance-hours per workspace each month. It has no private network ingress. Render's HTTPS endpoint remains reachable, with only minimal health reachable without a token. Vercel Hobby is for personal, non-commercial projects, and Fluid Compute functions have a maximum of 300 seconds. The application applies shorter backend request deadlines. A cold wake can therefore return a retryable error. Avoid keepalive traffic used only to bypass spin-down. [Render Free](https://render.com/docs/free) · [Render compute plans](https://render.com/docs/compute-plans) · [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Vercel limits](https://vercel.com/docs/functions/limitations)

Neon Free includes 1 GB storage, 100 compute unit-hours, and 5 GB public network transfer per project. Keep one worker with two connections per runtime pool and zero overflow, for at most 10 application connections. Reserve capacity for restore and migration tools. Monitor checkpoint growth and prune only according to an approved data-retention policy. Groq's organization-wide limits also apply. RoleLens permits one concurrent inference, four requests per rolling minute, and 60 per day across the guest and candidate assistants. Each candidate can submit two per minute and 12 per day. These process-local counters reset on restart. [Neon Free](https://neon.com/docs/introduction/plans) · [Neon connection pooling](https://neon.com/docs/connect/connection-pooling) · [Groq limits](https://console.groq.com/docs/rate-limits)

### Local verification

The isolated PostgreSQL verification ran the full Alembic chain and upgraded a separate v1 fixture from `0002` to `0010`. The upgraded fixture retained 200 jobs, all 180 populated vectors, and the fictional guest profile. The restricted guest reader could still read the synthetic data and lacked access to user accounts. Both databases passed `alembic check` with no drift. The full test suites passed with 223 backend tests and 19 frontend tests. Backend tests exercised restricted PostgreSQL roles, guest and private assistant tools, account erasure, old-session rejection, and two-candidate isolation.

The disposable database also passed a rollback from `0010` to `0009`, re-upgrade, and drift check. ESLint, TypeScript, and the Next.js production build passed. Chrome verification at 1366px and 390px covered guest and candidate navigation, bookmark persistence, account deletion and session replay, administrative access, keyboard focus, private cache headers, and cross-origin rejection.

The actual Render image occupies about 940 MB unpacked and 258 MB in compressed Docker content. A stock run with one-tenth of a CPU and 512 MiB with no swap reached healthy in 118.1 seconds after the other build and test jobs finished. It used 238.8 MiB idle and reached a 277.0 MiB peak. Guest recommendations took 0.40–1.00 s, candidate recommendations took 0.49 s, and administrator embedding regeneration took 1.31 s. Without Groq credentials, the assistant returned its expected retryable HTTP 503. The earlier run during concurrent builds missed the 15-minute deadline and Docker Desktop delayed stopping the container. Verify hosted cold starts before opening registration. [Render health checks](https://render.com/docs/health-checks)

A separate run warmed the image at one CPU, then used one-tenth of a CPU and 512 MiB with no swap for requests. The container used 296.7 MiB while idle and reached a cumulative peak of 391.2 MiB. Guest and candidate recommendations took 1.15 s and 0.91 s. A candidate assistant search using a simulated Groq response took 2.30 s and persisted the conversation. The guest assistant took 0.57 s with the same simulated provider. Administrator embedding regeneration took 0.86 s. Five PostgreSQL connections were observed, one for each runtime identity. Removing the reader login produced a safe HTTP 503. Restoring it returned subsequent requests to HTTP 200. These are local measurements against a disposable PostgreSQL instance; hosted TLS, network latency, and live Groq responses were outside this measurement.

The December 14, 2026 release scan found zero affected Python distributions across 100 packages. Full and production-only npm audits found no vulnerabilities after targeted updates to the development lockfile dependencies `cross-spawn` and `minimatch`. Gitleaks found no secrets in the tracked history or staged changes. Docker Scout reported one high-severity finding, CVE-2026-148636, and zero critical findings. Debian tracks the CVE against Perl source packages. The affected `CPAN::Meta::YAML` module is absent from the delivered runtime, and the application never invokes Perl. [Debian security tracker](https://security-tracker.debian.org/tracker/CVE-2026-148636)

Local automated sign-in tests use synthetic Google identities and Auth.js cookies. The production rollout also verified real Google sign-in, guest recommendations after the schema upgrade, and administrator promotion with session revocation and audit logging. Hosted cold-start latency varies, and future releases still need image advisory and recovery checks. Google OAuth branding verification is pending.

## Original v1 guest deployment

The portfolio topology uses Vercel Hobby for Next.js, Render Free for one FastAPI instance, Neon Free for a dedicated PostgreSQL project, and a Groq Free Plan key on the backend only. The Next.js application is the public entry point. Render Free cannot receive private network traffic and its service URL is reachable on the internet. The FastAPI application serves a minimal health response there and requires the server-to-server token for all data endpoints. The Render service has no writes or checkpoint routes. Neon uses verified TLS and a dedicated restricted PostgreSQL reader. [Vercel Hobby](https://vercel.com/docs/plans/hobby) · [Render Free limitations](https://render.com/docs/free) · [Neon secure connections](https://neon.com/docs/connect/connect-securely)

## Behavior and cost limits

The public catalog and candidate profile are fictional. Groq can select `search_jobs`, `get_profile`, and `explain_match`. Each public message allows one model call and one tool round. The app stores no public conversation history on the backend, and an explanation action supplies the job UUID from the results. Local mode keeps all four tools, including explicit authorized preference changes, and PostgreSQL chat persistence.

Public AI chat has a 500-character message limit, one shared inference slot, and a process-local budget of six requests per minute and 60 per rolling day. Counters reset on restart. Keep the Groq account on the Free Plan and use a dedicated key so the provider quota supplies the independent ceiling. The sample uses `openai/gpt-oss-120b`, which Groq recommends following retirement of Qwen 3 32B. When quota is exhausted or the model is unavailable, Guided Mode can still search and show explanations. [Groq model migration](https://console.groq.com/docs/changelog) · [Free Plan rate limits](https://console.groq.com/docs/rate-limits)

Render Free provides 512 MB RAM, 0.1 CPU, and spin-down after idle time. The Render build optimizes the full-precision ONNX graph from the pinned MiniLM model and stores it in ONNX Runtime's format. Startup loads the precompiled graph offline and warms it before the service reports healthy. Local Compose and the database embedding job still default to Sentence Transformers. Measure peak memory, startup time, and search latency on the actual free service before sharing the URL. Vercel Hobby and Neon Free also enforce quotas. [ONNX Runtime graph optimization](https://onnxruntime.ai/docs/performance/model-optimizations/graph-optimizations.html) · [Render compute plans](https://render.com/docs/compute-plans) · [Vercel function limits](https://vercel.com/docs/functions/limitations) · [Neon Free limits](https://neon.com/docs/introduction/plans)

The Render image applies targeted Debian updates to the glibc, OpenSSL, APT, and zlib packages flagged in the earlier scan. Check the built image again before publishing, since the base image and advisory database can change. [Debian glibc tracker](https://security-tracker.debian.org/tracker/CVE-2026-5435) · [Debian OpenSSL advisory](https://security-tracker.debian.org/tracker/DSA-6682-1) · [Debian APT tracker](https://security-tracker.debian.org/tracker/CVE-2026-109518) · [Debian zlib tracker](https://security-tracker.debian.org/tracker/CVE-2026-85091)

The LangSmith, LangGraph SDK and PostgreSQL checkpointer pins use their upstream `meteorjson` migrations. The build fails if `orjson` is importable and removes `pip` and its bundled libraries from the delivered runtime. Track an upstream replacement before Trail of Bits ends `meteorjson` maintenance on May 31, 2027. [LangSmith release](https://pypi.org/project/langsmith/0.16.12/) · [LangGraph checkpointer release](https://pypi.org/project/langgraph-checkpoint-postgres/3.3.0/) · [meteorjson support window](https://pypi.org/project/meteorjson/)

The December 14, 2026 OSV scan reported zero affected packages across 100 Python distributions in the final image. Docker Scout reported one high finding, CVE-2026-148636, against Debian's `perl-base`. The affected `CPAN::Meta::YAML` module is absent from the delivered image, and the application does not invoke Perl. Recheck this finding if the runtime image adds Perl modules. The frontend production dependency audit reported zero findings. [Debian Perl tracker](https://security-tracker.debian.org/tracker/CVE-2026-148636)

The final image passed a local Docker test limited to 0.1 CPU and 512 MB with no swap allowance. Peak backend memory was 323 MB. The host-side test took 558 seconds from invoking Docker to receiving the first healthy response, including Docker's launch delay. Once ready, Guided Mode returned results in 0.7 seconds and a live public Groq search completed in 15.1 seconds. Render allows a new deployment up to 15 minutes to pass health checks. A cold start after idle can still outlast a frontend request, so check that scenario from the hosted frontend before sharing it. [Render health checks](https://render.com/docs/health-checks)

## Deploy after validation

### 1. Neon Free

1. In the Neon console, create a **Free** project dedicated to the demo. Create the `rolelens_demo` database. In **Connect**, choose that database and the project owner role, and turn connection pooling off. Record the direct hostname and owner username. [Neon pgvector](https://neon.com/docs/extensions/pgvector)
2. In a private PowerShell terminal at the repository root, run the following commands. Record the printed fictional profile UUID and store the separate reader password in your password manager. The seeder applies Alembic, embeds all 200 synthetic jobs, and creates the reader and row policies.

   ```powershell
   Set-Location backend
   $env:POSTGRES_HOST = Read-Host 'Neon direct hostname'
   $env:POSTGRES_USER = Read-Host 'Neon owner username'
   $env:POSTGRES_PASSWORD = [Net.NetworkCredential]::new('', (Read-Host 'Neon owner password' -AsSecureString)).Password
   $env:POSTGRES_PORT = '5432'
   $env:POSTGRES_DB = 'rolelens_demo'
   $env:POSTGRES_SSLMODE = 'verify-full'
   $env:POSTGRES_SSLROOTCERT = 'certifi'
   $env:ROLELENS_PUBLIC_DEMO = '0'
   $env:ROLELENS_AGENT_DEMO_PROFILE_ID = [Guid]::NewGuid().ToString()
   $env:ROLELENS_DEMO_READER_PASSWORD = [Net.NetworkCredential]::new('', (Read-Host 'Separate reader password, at least 20 characters' -AsSecureString)).Password
   .\.venv\Scripts\python.exe -m scripts.seed_public_demo
   if ($LASTEXITCODE -ne 0) { throw 'Neon seeding failed' }
   $env:ROLELENS_AGENT_DEMO_PROFILE_ID
   Remove-Item Env:POSTGRES_PASSWORD, Env:ROLELENS_DEMO_READER_PASSWORD
   ```

3. Proceed when the command reports that the catalog, fictional profile and reader are ready. Close that PowerShell session to clear the remaining bootstrap variables. Keep the owner credentials in Neon and your password manager.

### 2. Render Free

1. Generate a random 64-character hexadecimal service token and save it in your password manager. Select **New → Blueprint** in Render. Connect `aayush-darakh/rolelens-ai`, choose `master`, and use the root `render.yaml`. Confirm **Free** and leave manual deployments enabled. [Render Blueprint specification](https://render.com/docs/blueprint-spec)
2. Set the requested environment values and create the service.

   | Variable | Value |
   | --- | --- |
   | `POSTGRES_HOST` | Direct Neon hostname |
   | `POSTGRES_PASSWORD` | Reader password created during seeding |
   | `ROLELENS_AGENT_DEMO_PROFILE_ID` | UUID printed by the seeder |
   | `ROLELENS_DEMO_SERVICE_TOKEN` | Random service token saved above |
   | `ROLELENS_LLM_API_KEY` | Dedicated Groq Free Plan key |

3. Confirm `POSTGRES_SSLMODE=verify-full` and `POSTGRES_SSLROOTCERT=certifi` in Render. This loads the CA bundle packaged with Python and keeps hostname verification enabled. For an existing service, save the environment changes and select **Manual Deploy → Deploy latest commit** on the `master` branch. Startup errors report the check stage, a fixed reason, and a SQLSTATE when PostgreSQL provides one. [PostgreSQL TLS verification](https://www.postgresql.org/docs/current/libpq-ssl.html) · [Render manual deploys](https://render.com/docs/deploys#manual-deploys)
4. Once the deploy is healthy, use the generated `https://<service>.onrender.com` base URL. Verify `GET /api/health` returns 200, direct `GET /api/demo/profile` returns 404, and `GET /api/health/db` returns 200 when you supply `x-rolelens-demo-token` in a private server-side request. Check Render's memory and CPU metrics during a warm search and after a cold start. [Render health checks](https://render.com/docs/health-checks)

### 3. Vercel Hobby

1. Import `aayush-darakh/rolelens-ai` into a **Hobby** project. Set **Root Directory** to `frontend` and **Production Branch** to `master`. Use the stable production hostname with HTTPS and no trailing slash. If Vercel only shows the hostname after the first deployment, set `ROLELENS_PUBLIC_DEMO=1` before that deployment and then redeploy once the exact origin is set. Public ingress rejects requests until an origin is configured. [Vercel environment variables](https://vercel.com/docs/environment-variables)
2. Add these **Production** environment variables and deploy the verified commit. The service token stays server-side.

   | Variable | Value |
   | --- | --- |
   | `ROLELENS_PUBLIC_DEMO` | `1` |
   | `ROLELENS_PUBLIC_ORIGIN` | `https://<production-vercel-domain>` |
   | `BACKEND_BASE_URL` | `https://<render-service>.onrender.com` |
   | `ROLELENS_DEMO_SERVICE_TOKEN` | Same secret token as Render |

3. Before sharing the URL, verify Overview, Recommendations, Candidate Profile, AI Conversation, Guided Mode and Insights from a separate client. Run a real Groq search. Check that mismatched origins, preference writes, history and arbitrary profile IDs are rejected. Confirm that the reader cannot write in a read-write transaction and the direct Render data routes require the token. Compare the deployed backend image and frontend dependency set against their scans. Resolve any new applicable high or critical findings and verify recovery after Render spins down.
