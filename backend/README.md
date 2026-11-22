# RoleLens AI backend

For an empty PostgreSQL database, follow the [first-time demo setup](../docs/LOCAL_DEMO.md#first-time-setup) to apply migrations, load the synthetic catalog, and create a fictional profile. The commands below describe native development and how each backend feature works.

## Synthetic jobs

Run these commands from `backend/` with the existing PostgreSQL Compose service running.

```powershell
.\.venv\Scripts\python.exe -m scripts.generate_jobs
.\.venv\Scripts\python.exe -m scripts.ingest_jobs
.\.venv\Scripts\python.exe -m pytest
```

The generator reproduces `data/synthetic_jobs.json` with seed `20261120`. Its jobs and companies are fictional, and the API labels records from the `rolelens-synthetic` source. Pass `--input` to ingest another JSON array following the same format. The command reports invalid rows and exits with status 1 if any failed. Valid rows are committed together.

Ingestion matches jobs by `source` and `source_job_id`. Changes to title, description, required skills, or preferred skills clear the stored embedding. Changes to company, location, work mode, employment type, or active status preserve it.

## Job listings

Use `GET /api/jobs` with `page`, `page_size` (default 20, maximum 100), and optional `active`, `location`, `work_mode`, and `employment_type` filters. Location matches a case-insensitive substring. Results are ordered by creation time descending, then UUID ascending.

## Job embeddings and semantic search

The embedding dependencies are Sentence Transformers, a CPU build of PyTorch, and NumPy. Run the installation command from `backend/` using the existing Python 3.13 environment.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

With PostgreSQL running and jobs already ingested, run the batch script.

```powershell
.\.venv\Scripts\python.exe -m scripts.embed_jobs
```

The script processes the synthetic source, including inactive jobs. The first use downloads the pinned [all-MiniLM-L6-v2 model](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) into the Git-ignored `backend/.cache/models/` directory. The model runs on CPU and produces 384-dimensional unit vectors. The optional `--batch-size` argument defaults to 32.

After running ingestion to apply changed job content, run the embedding script again. It fills missing vectors, replaces invalid ones, and skips valid vectors. Use `--force` for a deliberate refresh of all synthetic jobs, such as after a model or document-format change.

Start FastAPI from `backend/`.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --reload-dir app
```

From another PowerShell session, send a POST request to `/api/jobs/search/semantic` with JSON. A query can contain up to 500 characters, and `limit` accepts 1–20 results (default 5).

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/jobs/search/semantic `
  -ContentType 'application/json' `
  -Body '{"query":"Python backend internship building REST APIs","limit":1}'
```

The response includes the echoed query, ranked jobs, and the number of results returned.

```json
{
  "query": "Python backend internship building REST APIs",
  "results": [
    {
      "job_id": "1d86981d-dcb0-4eeb-9138-b69186ed844f",
      "title": "Python API Engineer Intern",
      "company": "Praxwillow Systems",
      "similarity_score": 0.7006326496224029,
      "location": null,
      "work_mode": "remote",
      "employment_type": "internship",
      "is_synthetic": true
    }
  ],
  "total_returned": 1
}
```

PostgreSQL computes exact cosine distances for active jobs with usable embeddings. The API reports cosine similarity as `1 − distance`, on a scale from −1 to 1. Higher scores indicate closer vector directions. Scores express textual similarity and should never be read as probabilities or job-fit percentages. Tied scores are ordered by job UUID.

Semantic search uses job titles, descriptions, and skill lists. It can miss exact skill matches and can return a different employment type, company, location, or work mode than the query mentions. Long input can be truncated at the model's token limit. The result list is ranked even when all scores are low.

## Keyword and hybrid search

Apply migration `0002` with PostgreSQL running.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```

PostgreSQL stores an English `tsvector` generated from the job row. Title has weight A, required skills B, preferred skills C, and description D. The active-job GIN index supports matching via `@@`. PostgreSQL maintains both the vector and index on ordinary inserts and updates, and `ts_rank` orders matches by weighted relevance. Equal keyword scores are ordered by job UUID. [PostgreSQL text search](https://www.postgresql.org/docs/17/textsearch-controls.html)

The keyword endpoint binds the query as text, lets PostgreSQL parse and stem it, and ORs the surviving lexemes using PostgreSQL-quoted terms. This allows partial matches on long queries. Blank input returns HTTP 422, and a query with only stopwords or punctuation returns an empty keyword list. Input is treated as plain text, so quotes and operators carry no special query syntax.

On PostgreSQL 17, `FastAPI`, `RAG`, `LangGraph`, `PostgreSQL`, `Docker`, `React`, and `Python` retain distinct lowercased lexemes. `REST APIs` becomes `rest` and `api`. The English parser keeps `LLM` and `LLMs` separate, retains `node.js`, and reduces both `C++` and `C#` to `c`. Search can miss acronyms expressed only as full phrases, synonyms, and spelling variants.

Send `{"query":"Python FastAPI PostgreSQL backend","limit":5}` to either endpoint. Both use the same input validation as semantic search.

- `POST /api/jobs/search/lexical` returns the query, ordered jobs with keyword scores and ranks, and the number returned. It runs entirely in PostgreSQL.
- `POST /api/jobs/search/hybrid` retrieves up to 40 keyword and 40 semantic candidates. It merges by job UUID and sums `1 / (60 + rank)` for each list that contains the job, with ranks starting at one. Its response includes final rank, RRF score, and each available source rank and score. Equal RRF scores are ordered by UUID. [Reciprocal Rank Fusion paper](https://doi.org/10.1145/1571941.1572114)

Keyword search matches indexed terms. Semantic search ranks by vector similarity and can surface conceptually related listings. RRF uses their rank positions, so the underlying keyword and cosine score scales stay separate. RRF scores express the strength of a candidate's placements and cannot be interpreted as match probabilities. Broad keyword queries can admit weak partial matches, and jobs beyond both candidate cutoffs cannot enter fusion. Both methods depend on what is present in the corpus.

Run the comparison against the seeded database from `backend/`. Quote each query and use `--candidate-limit` to tune the number collected per channel.

```powershell
.\.venv\Scripts\python.exe -m scripts.compare_search "Python backend internship building REST APIs" --limit 5
```

## Candidate profiles

**Local development only. Do not expose these unauthenticated endpoints as a public multi-user service.**

- `POST /api/profiles` creates a profile.
- `GET /api/profiles/{profile_id}` retrieves a profile.
- `PATCH /api/profiles/{profile_id}` replaces supplied preference lists and merges `constraints` by key. Within `constraints.hard_constraints`, it also merges the supplied policy fields so other hard rules stay in effect.
- `GET /api/profiles/{profile_id}/history` returns preference changes in chronological order. Each entry includes the changed field and its previous and new values.

Work modes use `remote`, `hybrid`, or `onsite`. Employment types use `internship`, `full-time`, or `contract`. Technical skills are stored in lowercase canonical form.

## Personalized job matching

**Local development only. Public access requires authorization.** The personalized endpoint reads saved candidate preferences and can return a bounded exclusion audit.

Save mandatory rules explicitly under `constraints.hard_constraints` using the existing profile API. Preferred roles, skills, locations, work modes, and the older `constraints.employment_types` remain soft. The initial formula uses roles and skills as ranking signals. Soft location, work mode, and employment preferences are available on the profile for later ranking work.

```json
{
  "preferred_roles": ["Python Backend Engineer"],
  "candidate_skills": ["Python", "FastAPI", "Postgres"],
  "constraints": {
    "hard_constraints": {
      "work_modes": ["remote", "onsite"],
      "locations": ["Bengaluru"],
      "employment_types": ["internship"]
    }
  }
}
```

- Omit a hard list or set it to `[]` for any value. Nonempty lists are allowlists. Inactive jobs always fail, and missing data fails the strict rule that needs it.
- A location without commas matches the complete first part of the job's location. A location with commas matches the complete label. PostgreSQL ignores letter case, repeated whitespace and spaces around commas for these comparisons. For example, `Bengaluru` matches `Bengaluru, India` and excludes `Bengaluru East`.
- A hard work-mode list that includes `remote` explicitly exempts remote jobs from the hard location rule. The example accepts remote internships anywhere and on-site internships in Bengaluru. With a location rule and no explicit remote allowance, the location rule applies to every work mode. A remote-only list paired with a nonempty location list returns HTTP 422 because the location rule would have no effect.
- PATCH a specific list to `[]` to clear that rule. The existing preference history records the policy change.

POST to `/api/jobs/search/personalized` with the profile's UUID. The query and result limit use the same validation as the other search routes.

```json
{
  "profile_id": "a2d447de-01d8-4ceb-a3f9-63bb04ef9981",
  "query": "Python backend and AI engineering internships",
  "limit": 5,
  "include_exclusions": false
}
```

Both PostgreSQL retrieval queries apply the hard rules **before** selecting up to 40 candidates per channel. Up to two preferred roles that share meaningful terms with the query can supply extra search context. The original query stays first, and the combined text is bounded at 500 characters. RRF merges the eligible lists, then all fused candidates are rescored before the requested limit is applied.

```text
score = 0.60 * normalized_rrf
      + 0.25 * required_skill_coverage
      + 0.10 * preferred_skill_coverage
      + 0.05 * preferred_role_relevance
```

- `normalized_rrf` divides the raw score by the theoretical maximum `2 / 61`. This keeps the scale stable across queries.
- Skill coverage divides matched unique listed skills by unique skills in the job list, using zero for an empty list. Matching uses the existing aliases, such as Postgres → PostgreSQL, React.js → React, and k8s → Kubernetes. Related skills earn credit only when the profile lists the same canonical skill.
- Role relevance uses the largest fraction of meaningful preferred-role terms found in the job title. Generic words such as engineer, developer and intern are excluded from that overlap calculation. Equal final scores are ordered by job UUID.

Each result includes its original retrieval rank, final rank, component scores, and grounded explanations from the saved profile and job listing. A missing profile skill is phrased as “Not listed in your profile.” The weights are initial engineering assumptions, and the ranking score is for ordering results within a request.

With `include_exclusions` set to `true`, the same endpoint returns up to five ineligible examples ordered by job UUID. Each lists the rules evaluated and the ones that failed, with codes such as `work_mode_unknown` or `employment_type_not_allowed`. The audit samples the eligible-policy complement across the corpus. If the policy leaves no eligible jobs, the response contains an empty results list.

The current synthetic listings lack explicit AI-agent, LLM, RAG, LangGraph, and retrieval-augmented generation coverage. Related evaluation and NLP jobs may appear because of retrieval overlap. Explanations report the available evidence, and the ranking score carries no claim about hiring likelihood or dataset relevance quality.

## Retrieval evaluation and benchmarking

`evals/relevance.json` contains 28 information needs and 316 provisional Codex judgments keyed by stable `source_job_id`. Labels were assigned from the synthetic catalog's titles, responsibilities, requirements, preferences, and employment metadata before inspecting search rankings. The fixture covers exact skills, paraphrases, ambiguous requests, and unsupported intents. Grade 0 means irrelevant, 1 means partial, 2 means relevant, and 3 means highly relevant. Unjudged results count as grade 0. The judgments are incomplete and need independent human review.

To review the fixture, read the query as an information need, inspect active records in `data/synthetic_jobs.json`, and grade candidate jobs without viewing retrieval output. Include relevant jobs across the full catalog, record a rationale for each decision, and resolve reviewer disagreements before publishing a revised fixture version. Keep a coverage gap only when no active job reaches grade 2. Review revisions separately from algorithm changes.

With PostgreSQL running and the existing jobs and embeddings loaded, run this command from `backend/`.

```powershell
.\.venv\Scripts\python.exe -m evals.run_benchmark
```

The CLI accepts `--repeats`, `--fixture`, and `--output`. The default run uses three repeats and atomically publishes the validated JSON at `evals/reports/latest.json`. `GET /api/evaluation/report` reads the stored artifact. It returns `404` for a missing report and a sanitized `503` for one that cannot be read or validated. The artifact is self-contained for later packaging. HTTP requests and dashboard loads only read it.

All retrieval methods use the same query, active-catalog snapshot, and top-ten output limit. Keyword uses PostgreSQL full-text ranking. Semantic uses pgvector cosine-distance ordering with the pinned local model. Hybrid uses the production RRF implementation with 40 candidates per channel. Personalization runs separately. Model loading and method warm-ups occur before timing. Observations include in-process query encoding where applicable, SQL, and result construction. Timings omit network and metric calculation, use `perf_counter`, and rotate method order. p50 is the median. p95 uses the nearest rank with at least 20 observations.

| Metric | Calculation |
|---|---|
| Precision@5 | Relevant results in the top five divided by five, even for a short result list. |
| Recall@10 | Relevant results in the top ten divided by known relevant jobs for the query. |
| nDCG@5 | Discounted gain with `2^grade − 1` and `log2(rank + 1)`, divided by the ideal discounted gain. |
| MRR@10 | Mean reciprocal rank of the first relevant result, with zero when none appears in the top ten. |

Grades 2 and 3 count as relevant for binary metrics. Duplicate IDs use their first occurrence. All four macro averages weight the 24 covered queries equally. The four coverage gaps remain in the per-query report and latency measurements. Those queries have zero precision and reciprocal rank and unavailable recall and nDCG. [Ranked retrieval evaluation](https://nlp.stanford.edu/IR-book/html/htmledition/evaluation-of-ranked-retrieval-results-1.html) · [Graded cumulative gain](https://www.fi.muni.cz/~xkohout7/Research/clanky_cizi/evaluation/p422-jarvelin.pdf)

The stored run measured 180 active listings out of 200 and collected 84 timing observations per method.

| Method | Precision@5 | Recall@10 | nDCG@5 | MRR@10 | p50 | p95 |
|---|---:|---:|---:|---:|---:|---:|
| Keyword | 0.750 | 0.686 | 0.808 | 0.869 | 5.35 ms | 8.51 ms |
| Semantic | 0.792 | 0.737 | 0.821 | 0.875 | 34.26 ms | 54.37 ms |
| Hybrid RRF | 0.808 | 0.767 | 0.852 | 0.972 | 42.03 ms | 65.56 ms |

Hybrid nDCG beat both baselines on 3 queries and fell below at least one baseline on 7. For the ambiguous model-platform query, keyword retrieved none of the known relevant jobs in its top ten and hybrid had the highest nDCG. For responsive web internships, semantic nDCG was 0.675 and hybrid nDCG was 0.202. Coverage gaps include RAG with citations, LangGraph with conversation checkpoints, chat LLM fine-tuning and serving, and automotive embedded Rust. These are local measurements on a small synthetic corpus with provisional labels. They provide no statistical significance or real-world hiring guarantee. Live LLM quality remains outside this benchmark.

The constraint suite uses real PostgreSQL and production profile, ranking, and filter services in temporary tables. A rolled-back transaction isolates all probe rows and preference changes. It passed nine cases with zero violations across 25 returned jobs. The pre-limit case first confirms an eligible probe is absent from both unrestricted top-40 lists, then checks that filtering recovers it. The regular demo profile and catalog are outside the write scope.

For reproducibility, keep the catalog, embeddings, fixture, PostgreSQL and pgvector versions, and candidate limits fixed. The report records the fixture hash, catalog hash, model revision, versions, and repeats. The catalog hash includes stored IDs, which break retrieval ties. Reingestion with different IDs or a different machine can change tie order or timing. Run `pytest -q tests/test_evaluation.py` from `backend/` using the existing virtual environment to exercise the metrics, probes, and API.

## Career agent

**Local demo only. Public use requires authentication and profile authorization.** The chat and history routes accept one server-configured demo profile. Set up a profile with synthetic preferences through `POST /api/profiles` and use its returned UUID.

Install the pinned requirements in the existing virtual environment. Set these values in the Git-ignored root `.env` or in the backend process environment.

| Variable | Purpose |
|---|---|
| `ROLELENS_AGENT_DEMO_PROFILE_ID` | UUID of the fixed local demo profile |
| `ROLELENS_AGENT_MODEL` | Set to `gpt-5.4-mini` for OpenAI. The model is configurable and `OPENAI_MODEL` is a fallback. |
| `ROLELENS_LLM_API_KEY` | Provider API credential. `OPENAI_API_KEY` is a fallback. |
| `ROLELENS_LLM_BASE_URL` | Optional OpenAI-compatible API base URL. `OPENAI_BASE_URL` is a fallback. With both absent, OpenAI's API base is used. |
| `ROLELENS_AGENT_MAX_TOOL_ROUNDS` | Argument-selection attempt limit from 1 to 8. Defaults to 4. |

The provider must have API access and any required API billing configured. Public profile UUIDs are not authorization tokens. Keep credentials in the environment and use synthetic data when sending demo prompts to an external provider. [ChatOpenAI configuration](https://docs.langchain.com/oss/python/integrations/chat/openai)

Start a conversation by omitting `conversation_id` in a JSON request to `POST /api/agent/chat`. Replace the example profile UUID with the configured demo UUID.

```json
{
  "profile_id": "a2d447de-01d8-4ceb-a3f9-63bb04ef9981",
  "message": "Find remote Python backend internships"
}
```

The response includes the server-generated `conversation_id`, `assistant_response`, `tools_invoked`, and `recommendations`, plus `profile`, `match_explanation`, or a safe `error` where applicable. Tool names and structured recommendations describe the current request. To continue, send the returned conversation UUID with the same profile UUID.

```json
{
  "profile_id": "a2d447de-01d8-4ceb-a3f9-63bb04ef9981",
  "conversation_id": "455675d6-b1cb-4ab9-9c03-45c8a9e8f280",
  "message": "Explain how the first recommendation fits my FastAPI experience"
}
```

Fetch the saved transcript with `GET /api/agent/conversations/{conversation_id}/messages?profile_id={profile_id}`. It returns the conversation UUID and chronological `messages`, each with a `role` of `user` or `assistant` and display `content`. History retrieval requires the configured profile and a working checkpoint database. It works without an LLM credential.

Chat returns HTTP 503 for an unavailable or unconfigured provider. Both routes return HTTP 503 for database outages, HTTP 404 for an unknown conversation or unauthorized profile, HTTP 422 for invalid UUIDs or input, and HTTP 409 when a turn is running or the saved state is incomplete or unreadable.

| Tool | Behavior |
|---|---|
| `search_jobs` | Calls personalized retrieval with the saved hard constraints and the query and result limit. Simple positive work-mode and employment terms in the user's message can further narrow this request. |
| `get_profile` | Returns the saved candidate profile and preferences. |
| `update_preferences` | Validates the requested fields, calls the existing profile service, and confirms the update after the write commits. For example, “Change my work preference to remote only” sets a hard work-mode allowlist. |
| `explain_match` | Uses a job UUID named in the message or taken from recent recommendations in the same conversation. It checks current eligibility, skills, coverage, and role alignment. |

A LangGraph `StateGraph` alternates between a model node and a validating tool node. Invalid arguments can be retried within the configured limit. A completed operation ends the graph with a server-rendered factual response. The model receives up to 20 recent display messages, capped at 3,000 characters each, plus references to jobs previously recommended in that conversation. Raw tool arguments and results stay in request-local state. Agent tracing is disabled for this request path.

### Conversation and profile memory

Conversation memory belongs to a profile and conversation UUID pair. LangGraph checkpoints store the user and assistant turns, compact tool outcomes, and job UUID references. Candidate memory belongs to the profile. Saved preferences and their audit history live in the existing profile tables and apply across conversations. Search and explanations check current database-backed constraints on every turn. A preference write requires an explicit field and target value in the current user message.

FastAPI opens a shared psycopg connection pool at startup and closes it at shutdown. LangGraph’s official `PostgresSaver.setup()` initializes `checkpoint_migrations`, `checkpoints`, `checkpoint_blobs`, and `checkpoint_writes` in the dedicated `rolelens_agent` schema. It can run again on subsequent startups. These tables are managed by the saver and live outside the Alembic-managed application schema. The server derives the internal thread ID from the verified profile UUID and the conversation UUID. A PostgreSQL advisory lock serializes each conversation’s requests, and synchronous writes preserve completed state across backend restarts.

Returning to a completed conversation appends a new turn. If an interruption leaves an incomplete turn, start a new conversation. The backend rejects the incomplete turn to avoid replaying a preference write that may already have committed. New conversations still use the saved profile preferences. The demo retains full display history without pagination or automatic expiry. Longer-term deployment would need authentication, history pagination and retention controls, and a recovery policy for interrupted turns.

Run the agent tests from `backend/` with PostgreSQL running. They use mocked chat models and real checkpoint tables in a temporary schema. Demo profile changes are rolled back and the test schema is removed.

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_agent.py tests/test_agent_memory.py
```

### Live OpenAI smoke test

1. In the ignored project-root `.env`, set `ROLELENS_AGENT_MODEL=gpt-5.4-mini` and set `ROLELENS_LLM_API_KEY` to an API key for an OpenAI project with model access and API billing. You can also supply `OPENAI_API_KEY` through the local process environment. Enter the key in your editor or secret manager and keep it out of terminal commands, source control, and screenshots. Leave the base URL unset to use OpenAI. Restart any running backend after updating these settings. [GPT-5.4 mini model and pricing](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
2. Use the configured fictional smoke profile or create one via `POST /api/profiles` with the following payload. Set `ROLELENS_AGENT_DEMO_PROFILE_ID` in `.env` to the returned `id`. The smoke script checks the marker and profile values before sending data to the provider or changing a preference.

   ```json
   {
     "preferred_roles": ["AI Engineer", "Python Backend Engineer"],
     "candidate_skills": ["Python", "FastAPI", "PostgreSQL", "LangGraph", "RAG"],
     "location_preferences": [],
     "work_mode_preferences": [],
     "constraints": {
       "rolelens_live_demo": true,
       "hard_constraints": {"employment_types": ["internship"]}
     }
   }
   ```

3. Start PostgreSQL and ensure the existing synthetic jobs and embeddings are available. From `backend/`, run the script with the explicit live flag. It starts its own local FastAPI lifespans and connects to the existing PostgreSQL service. A separate HTTP server is optional.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.smoke_agent_live --live
   ```

Omit `--live` for a no-network skip. The script loads the local embedding model before making a provider request. With the model already cached, you can set `HF_HUB_OFFLINE=1` to avoid Hugging Face metadata requests during that load. A live run allows at most four billable model requests, with one model attempt per turn and zero SDK retries. OpenAI bills input and output tokens. Later turns include recent conversation history and tool definitions as input.

| Scenario | Expected tool and check |
|---|---|
| A | `get_profile` returns the PostgreSQL profile and its saved skills and preferences. |
| B | `search_jobs` returns active internship recommendations whose IDs and listing details match PostgreSQL. |
| C | `update_preferences` commits the remote-only setting and creates one audit event before the response confirms the update. |
| D | `search_jobs` resumes the same conversation after restarting the app resources, returns only remote internships, and leaves preference history unchanged. |

The script leaves the fictional profile remote-only and keeps the smoke conversation for review. On a repeat run, it clears that profile’s earlier remote-only setting before A and records the reset separately through the profile API. The run stops at the first failed check. A successful preference write can persist if a later check fails. The model can choose an unexpected tool or produce invalid arguments, which fails the smoke run within its request budget. Use the marked fictional profile and local synthetic catalog.

| Chat error | What to check |
|---|---|
| `agent_not_configured` | Check the API key, model, and demo profile settings. |
| `model_authentication_failed` | Confirm the key is active and belongs to a project that can access the model. Upstream authentication or permission errors appear as a safe HTTP 503. |
| `model_rate_limited` | Check the project’s rate limits and API billing or quota. The script exits without retrying the request. |
| `model_unavailable` | Check the model identifier, OpenAI service status, and connectivity. |

Offline tests exercise the OpenAI request format and provider error handling through a mocked HTTP transport and use real PostgreSQL for profiles and checkpoints. [OpenAI API error codes](https://developers.openai.com/api/docs/guides/error-codes)

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_agent_live_smoke.py
```
