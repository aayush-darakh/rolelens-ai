# RoleLens AI frontend

**Intelligent Career Discovery** is a local dashboard for the RoleLens AI career recommendation project. It uses Next.js App Router, React, TypeScript, Tailwind CSS, and ESLint. Node.js 26 and npm 11 were used for local verification.

## Local setup

From `frontend/` in Windows PowerShell, install the locked dependencies and create the local environment file if needed.

```powershell
npm.cmd ci
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

Set `ROLELENS_DEMO_PROFILE_ID` in `frontend/.env.local` to the same fictional UUID returned by `POST /api/profiles` and used by Compose in the root `.env`. The server-only `BACKEND_BASE_URL` defaults to `http://127.0.0.1:8000`. Keep both variables server-side and keep credentials out of the frontend environment. A missing profile produces an explicit error. [First-time demo setup](../docs/LOCAL_DEMO.md#first-time-setup)

To connect the dashboard, start the existing PostgreSQL service from the project root and run FastAPI from `backend/`.

```powershell
# From the project root
docker compose up -d db

# From backend/
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From `frontend/`, run `npm.cmd run dev` and open `http://localhost:3000`. The development and production start commands bind to localhost.

## Dashboard behavior

The Overview has desktop and mobile navigation and a system status panel. On load and when you select **Refresh status**, Next.js checks FastAPI's `GET /api/health` and `GET /api/health/db` on the server. The panel reports API connectivity and database health separately. If FastAPI is offline, the dashboard stays usable and database health appears as unknown. `GET /api/health` on port 3000 exposes the same two sanitized status values.

**Candidate Profile** shows the configured fictional profile. Select **Edit Profile** to add or remove technical skills, roles, and preferred locations. You can also choose soft work modes and employment types, and set mandatory work modes, employment types, and locations. **Save Changes** sends only changed fields. FastAPI normalizes and deduplicates values and commits the update before the dashboard confirms it. **Cancel** discards the draft. An unchanged save creates no preference event. Use **Refresh profile** to pull the latest saved values and history.

Soft preferences do not exclude jobs. Hard constraints are applied by FastAPI before ranking. Leave a mandatory category empty to allow any value for that category. For a mandatory location, enter a city or a full location label such as `Bengaluru, India`. Remote-only work cannot have a mandatory location. When Remote and another mode are both allowed, the location requirement applies to non-remote jobs. Saved hard constraints take precedence over search wording on the next search.

The **Preference History** activity list shows supported fields that changed, their previous and new values, and their saved timestamps, newest first. It refreshes after a successful save. The server excludes profile identifiers and unrelated constraint metadata from the browser response.

Next.js reads and patches the demo profile via `GET` and `PATCH /api/profile` and retrieves the activity list via `GET /api/profile/history`. The server uses `ROLELENS_DEMO_PROFILE_ID` for all upstream `GET` and `PATCH /api/profiles/{profile_id}` requests and for `GET /api/profiles/{profile_id}/history`. The routes reject unknown fields, client-supplied identities, and cross-origin or non-local requests. PostgreSQL writes and audit events remain in FastAPI.

**Job Recommendations** accepts a natural-language query and an optional limit from 1 to 20, defaulting to 5. The same-origin `POST /api/recommendations` route validates those fields and the optional exclusion flag. Next.js attaches the configured profile when it calls FastAPI's `POST /api/jobs/search/personalized`. The browser cannot select another profile. FastAPI filters against saved mandatory constraints, combines lexical and semantic retrieval, and reranks eligible results with skill and role evidence. Search wording guides retrieval. Mandatory filters come from the stored profile.

Ranking scores are relative ordering signals for the current request on a 0–1 scale. They do not estimate hiring probability. Expand a result to see the backend's score breakdown, skill comparisons, role alignment, and constraint evidence. The optional exclusion audit returns up to five catalog examples. The listings are synthetic and represent no active vacancies. Coverage and result quality depend on the demo catalog and the saved profile.

## Evaluation and Insights

Open **Evaluation / Insights** to view the latest stored retrieval and constraint benchmark. The Next.js server reads `GET /api/evaluation/report` from FastAPI, validates the response, and renders an overview, comparison table, nDCG chart, failure examples, constraint cases, and provenance. **Refresh report** reloads the artifact. A missing report, malformed response, or stopped backend displays an explicit status. The dashboard never runs the benchmark.

Generate the report from `backend/` with `.\.venv\Scripts\python.exe -m evals.run_benchmark` using the existing virtual environment. The published run scored 24 of 28 queries against 180 active synthetic jobs. Hybrid mean nDCG@5 was 0.852, semantic was 0.821, and keyword was 0.808. Keyword was fastest in these warmed local measurements. The constraint suite observed zero violations in 25 returned jobs across nine cases.

Precision@5 measures the fraction of five positions occupied by grade 2–3 jobs. Recall@10 measures the fraction of known relevant jobs recovered. nDCG@5 rewards higher grades earlier in the list. MRR@10 averages the reciprocal rank of the first relevant job. The fixture's provisional Codex judgments come from catalog evidence. Reviewers can improve them by independently grading active jobs before comparing rankings and documenting disagreements. The coverage gaps describe missing RAG, LangGraph, chat LLM fine-tuning, and embedded Rust work. Results describe this synthetic benchmark and provide no hiring guarantees or live LLM quality assessment. See the [backend evaluation guide](../backend/README.md#retrieval-evaluation-and-benchmarking) for the rubric, limitations, and reproduction details.

## Career Assistant

Open **Career Assistant** from the dashboard to use four guided actions.

- **Find Matching Jobs** submits a job-search query to `POST /api/recommendations`. The existing Next.js route supplies the configured demo profile and FastAPI applies its saved hard constraints.
- **Show My Profile** loads the latest saved profile from `GET /api/profile` through the existing server route.
- **Explain a Recommendation** lets you select a returned job and review its saved skill comparisons, role alignment, constraint evidence, ranking components, and reasons. It uses the evidence included in the search result.
- **Manage Preferences** opens the existing Candidate Profile editor.

The assistant separates its action timeline, shared job and profile components, and same-origin client requests. Profile and recommendation requests keep the existing localhost and origin checks. Guided Mode uses deterministic retrieval, including local embeddings, and handles a failed or empty search without clearing earlier turns. Its activity exists in the current page state. LangGraph checkpoint storage is reserved for the backend's live agent conversations.

**AI Conversation Mode** is informational until an LLM provider is configured. A future integration can add a separate server-side adapter for `POST /api/agent/chat`. That adapter would attach the server-selected `profile_id`, send `message` and an optional `conversation_id`, and handle `assistant_response`, current `tools_invoked`, structured results, and safe errors. The returned conversation UUID can resume a LangGraph conversation through the backend. This milestone sends only profile and recommendation requests.

## Local demo boundary

The profile and recommendation features are for a single fictional demo. Use the supplied localhost bindings and keep both servers off public networks. The frontend checks the local host and rejects cross-origin search requests. It has no user authentication and must not be exposed publicly or placed behind a proxy that rewrites public traffic as localhost. Keep real candidate data out of this setup.

## Development commands

| Command | Purpose |
|---|---|
| `npm.cmd run dev` | Start the development server |
| `npm.cmd run typecheck` | Generate Next.js route types and check TypeScript |
| `npm.cmd run lint` | Run ESLint |
| `npm.cmd test` | Run profile, Guided Mode, and evaluation parsing tests |
| `npm.cmd run build` | Build the production app |
| `npm.cmd run start` | Serve the production build locally |

For a manual end-to-end check, use a separate fictional profile and override `ROLELENS_DEMO_PROFILE_ID` in the frontend process environment. Verify save, cancel, history ordering, and a search after changing the mandatory work mode to remote-only. The checked-in example and local settings can continue pointing to the regular demo profile.

To verify Guided Mode, start FastAPI and PostgreSQL, open `/assistant`, search for Python backend internships, and compare a result's evidence and the profile view with the corresponding backend responses. Use an isolated fictional profile with a mandatory location absent from the catalog to check the empty state. Stop the local verification FastAPI listener to check that the search query and earlier turns remain visible when a request fails. No provider credential is required.
