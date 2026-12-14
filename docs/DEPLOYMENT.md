# Free-tier public demo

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
