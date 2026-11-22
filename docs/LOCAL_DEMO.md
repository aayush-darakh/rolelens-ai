# Run the RoleLens AI demo

Use an existing checkout and run the PowerShell commands from the repository root unless indicated otherwise. You need Docker Desktop with Linux containers and Docker Compose. Allow access to container registries and package indexes for the first image build, and to Hugging Face for a fresh model cache. Use ports `3000`, `8000`, and `5433` for this local stack.

## First-time setup

Use these steps for an empty database. If your volumes already contain the demo catalog and profile, keep the existing configuration and go to [Start with populated volumes](#start-with-populated-volumes).

1. Create the root `.env` if it is missing. Open it locally and replace `POSTGRES_PASSWORD` with a new development password before PostgreSQL starts. Keep `ROLELENS_DEMO_PROFILE_ID` empty until you create the profile.

   ```powershell
   if (!(Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
   docker compose config --quiet
   ```

2. Start PostgreSQL and FastAPI, then apply the schema. The database's initialization script enables pgvector on the first initialization. FastAPI warms the pinned CPU model before its health check succeeds. The cache-warm restart measured during release QA took approximately 119.7 seconds, and a first download can take longer.

   ```powershell
   docker compose up -d --build --wait --wait-timeout 240 db backend
   docker compose exec -T backend python -m alembic upgrade head
   ```

3. Load the checked-in synthetic catalog and create its embeddings. The production backend image excludes the local scripts and data, so the one-off containers mount them read-only. Both commands target the same Compose database as FastAPI. Ingestion matches existing records by source and source job ID. Embedding generation skips already valid vectors.

   ```powershell
   $backendRoot = (Resolve-Path -LiteralPath backend).Path
   $scriptMount = $backendRoot + '/scripts:/app/scripts:ro'
   $dataMount = $backendRoot + '/data:/app/data:ro'
   docker compose run --rm --no-deps -v $scriptMount -v $dataMount backend python -m scripts.ingest_jobs
   docker compose run --rm --no-deps -e HF_HUB_OFFLINE=1 -v $scriptMount backend python -m scripts.embed_jobs
   ```

   A successful empty-database setup has 200 jobs, 180 active jobs, and 200 embeddings. The named model cache lets the embedding command run offline after backend warmup.

4. Create a fictional candidate profile through FastAPI. Copy the printed ID into `ROLELENS_DEMO_PROFILE_ID` in the root `.env`, then start the frontend. Use fictional data throughout the demo.

   ```powershell
   $demoProfileRequest = @{
     preferred_roles = @('Python Backend Engineer', 'AI Engineering Intern')
     candidate_skills = @('Python', 'FastAPI', 'PostgreSQL', 'Git')
     constraints = @{ hard_constraints = @{ employment_types = @('internship') } }
   }
   $createdDemoProfile = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/profiles' `
     -ContentType 'application/json' -Body ($demoProfileRequest | ConvertTo-Json -Depth 5)
   $createdDemoProfile.id

   # After saving ROLELENS_DEMO_PROFILE_ID in .env
   docker compose up -d --build --wait --wait-timeout 240 frontend
   docker compose ps
   ```

   Compose reads the frontend profile ID from the root `.env`. Existing projects can retain their `ROLELENS_AGENT_DEMO_PROFILE_ID` fallback. Native Next.js development uses `frontend/.env.local` and the same fictional UUID. [Native frontend setup](../frontend/README.md#local-setup)

The first-time data setup was checked end to end against an isolated empty PostgreSQL instance with the built images and an existing model cache. It produced 200 jobs, 180 active jobs, 200 embeddings, and five eligible internship recommendations through Next.js. Image downloads and a fresh model download remain network-dependent prerequisites for a new machine.

## Start with populated volumes

Keep the original local database password and the fictional profile UUID in the root `.env`. The password must match the PostgreSQL role that was initialized with the volume. Use `docker compose exec -T backend python -m alembic current` to inspect the schema and apply `upgrade head` if it needs migration. Populated volumes already include the catalog and embeddings, so start the services directly.

```powershell
docker compose up -d --build
docker compose ps
```

| Service | Local address |
| --- | --- |
| Dashboard | [http://localhost:3000](http://localhost:3000) |
| FastAPI documentation | [http://localhost:8000/docs](http://localhost:8000/docs) |
| PostgreSQL | `127.0.0.1:5433` |

Use `docker compose stop` to stop services. `docker compose down` also removes their containers and network while preserving the named volumes. Keep those volumes to retain the local database and cached model.

## Five-minute walkthrough

1. Open **Overview** and confirm FastAPI and PostgreSQL show healthy status.
2. Open **Job Recommendations** and search `Find Python backend internships.` Expand one result to review skill evidence, mandatory-rule matches, and the ranking components.
3. Open **Candidate Profile** to see the saved skills and internship requirement. Use **Cancel** for a read-only demonstration of editing. Save an intentional edit on a separate fictional profile to show the history on a shared demo machine.
4. Open **Career Assistant**. Use **Show My Profile**, **Find Matching Jobs**, and **Explain a Recommendation**. These actions call the deterministic profile and search services.
5. Open **Evaluation / Insights** to compare keyword, semantic, and hybrid retrieval and inspect the reported failure cases. The page reads the stored report.

![Real search results from the RoleLens AI demo](assets/personalized-recommendations.webp)

## Tests and troubleshooting

Run backend tests against the local migrated database with Python 3.13.17. From `backend/`, create and install the virtual environment if this is your first native development run.

```powershell
if (!(Test-Path -LiteralPath .venv)) { python -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic check
```

From `frontend/`, use the pinned package lock. Node.js 26 and npm 11 were used for verification.

```powershell
npm.cmd ci
npm.cmd test
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
```

For model initialization failures, check `docker compose logs --tail=100 backend` and make sure a fresh cache can reach Hugging Face. If the dashboard reports a missing profile, verify the fictional UUID in the root `.env` and recreate the frontend with `docker compose up -d frontend`. See [evaluation reproduction](EVALUATION.md#reproduce-the-benchmark) and the [local security boundary](RELEASE_READINESS.md#security-and-image-review).
