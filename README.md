# RoleLens AI — Intelligent Career Discovery

RoleLens AI is a full-stack job recommendation platform that combines PostgreSQL text search, local semantic embeddings, and profile-aware ranking. It shows which skills, preferences, and mandatory requirements contributed to each result. The local demo uses 200 fictional job listings, including 180 active listings, and a single fictional candidate profile.

The [live site](https://rolelens-ai.vercel.app) runs the read-only v1 guest demo. The `feature/rolelens-v2` branch adds private candidate workspaces, Google sign-in, and administration. See the [v2 local setup](docs/V2_AUTHORIZATION.md#isolated-development-setup) and [v1-to-v2 deployment guide](docs/DEPLOYMENT.md#upgrade-the-live-v1-demo-to-v2).

![RoleLens AI overview with workspace navigation and live backend and database status](docs/assets/overview.webp)

[Run the demo](docs/LOCAL_DEMO.md) · [Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) · [Release readiness](docs/RELEASE_READINESS.md)

## What it does

- **Search the catalog.** Compare lexical search, MiniLM vector search, and hybrid retrieval with Reciprocal Rank Fusion (RRF).
- **Personalize and explain results.** Apply mandatory eligibility rules before retrieving candidates, then rerank eligible results using skill and role evidence. Inspect score components and exclusion examples.
- **Edit preferences.** Save candidate skills, roles, locations, and work modes, and review their change history.
- **Use the Career Assistant.** Guided Mode works without an LLM key. AI Conversation Mode uses Groq to select a validated LangGraph tool. Local conversations resume from PostgreSQL checkpoints and explicit preference updates are audited.
- **Inspect benchmark results.** The Insights dashboard reads an offline evaluation artifact with ranking metrics, failure examples, constraint checks, and provenance.
- **Candidate workspace in v2.** Sign in with Google, create a private profile, save jobs, track the status of applications, and revisit assistant conversations. The tracker records progress and does not submit applications. The privacy settings explain Groq processing and provide account deletion after a recent sign-in.
- **Administrator workspace in v2.** Review activity and audit events, manage the synthetic catalog and embeddings, and disable or reactivate candidate accounts.

## Architecture

```mermaid
flowchart LR
    Browser[Guest, candidate or administrator] --> Next[Next.js and Auth.js]
    Next <-->|OpenID Connect| Google[Google sign-in]
    Next -->|Separate guest and auth tokens| API[FastAPI]
    API -->|Verify opaque session and role| DB[(PostgreSQL with pgvector)]
    API --> Search[Retrieval and personalized ranking]
    Search --> DB
    Search --> Model[MiniLM using local Sentence Transformers or hosted ONNX]
    API --> Profile[Profiles, preferences, bookmarks and applications]
    Profile --> DB
    API --> Report[Stored evaluation report]
    API --> Agent[LangGraph conversation graph]
    Agent --> Groq[GroqCloud tool selection]
    Agent -. shared services .-> Search
    Agent -. conversation checkpoints .-> DB
```

| Stack | Responsibility |
| --- | --- |
| Next.js 16.4.6, React 19.3.0, TypeScript, Tailwind CSS, Auth.js | Guest dashboard, Google login and private server-rendered workspaces |
| Python 3.13.17, FastAPI, SQLAlchemy, Alembic | APIs, transactions, schema migrations, and application services |
| PostgreSQL 17.12 and pgvector 0.8.7 | Full-text search, 384-dimensional vectors, profiles, history, and checkpoints |
| Sentence Transformers, CPU PyTorch and ONNX Runtime | Pinned `all-MiniLM-L6-v2` embeddings and offline startup in the Render runtime |
| LangGraph and Groq | Bounded tool selection, authorized tool execution and PostgreSQL-backed conversation state |
| Docker Compose | Local frontend, backend, database, and persistent volumes |

Guest reads use a dedicated PostgreSQL login scoped to the fictional profile and catalog. Candidates own their profiles, preference events, bookmarks, tracked applications and conversations. Auth.js resolves a revocable server session and FastAPI sets transaction-local account context for PostgreSQL row-level security. Administration, account registration, and checkpoints each have separate database logins. See [authorization and ownership](docs/V2_AUTHORIZATION.md).

Search applies hard eligibility filters before retrieval, combines weighted text search with 384-dimensional vector similarity through RRF, then reranks for skill and role fit. The LangGraph workflow offers search, profile lookup, match explanation, and a separately confirmed preference update in the private assistant. Guest mode keeps read-only tools, and Guided Mode uses the same application services without calling Groq. See [architecture](docs/ARCHITECTURE.md) and [free-tier limits](docs/DEPLOYMENT.md#free-tier-operating-limits).

## Quick start

Use Docker Desktop with Linux containers and Docker Compose. Keep ports `3000`, `8000`, and `5433` available. The first image build needs registries and package indexes. A fresh model cache needs access to Hugging Face.

- **Empty database or first checkout.** Follow the [first-time setup](docs/LOCAL_DEMO.md#first-time-setup) to create `.env` from the template, apply Alembic migrations, load the supplied synthetic catalog, generate embeddings, and select a fictional profile UUID.
- **Existing populated volumes.** Keep the database secret and fictional profile UUID already configured in `.env`. Run the following from the repository root.

```powershell
docker compose up -d --build
docker compose ps
```

Open the [dashboard](http://localhost:3000) or [FastAPI documentation](http://localhost:8000/docs). PostgreSQL listens locally at `127.0.0.1:5433`. The backend warms the embedding model before serving. One measured restart with the model already cached took approximately **119.7 seconds** from restart command to a successful health response. Startup varies with the host and model cache.

To enable AI Conversation Mode, configure `ROLELENS_AGENT_DEMO_PROFILE_ID`, `ROLELENS_LLM_API_KEY`, `ROLELENS_AGENT_MODEL=openai/gpt-oss-120b`, and `ROLELENS_LLM_BASE_URL=https://api.groq.com/openai/v1` in the ignored root `.env`. For native development, `backend/.env` takes precedence over the root file. With Compose, pass both files explicitly if settings are stored in `backend/.env`.

```powershell
docker compose --env-file .env --env-file backend/.env up -d --build
```

Use plain `docker compose up -d --build` when all settings are in the root `.env`. Visit `/assistant` and try “Find Python backend internships.” Conversation Mode sends the message to Groq for tool selection. Read and write actions remain in the backend. Use a disposable fictional profile for live write tests. [Groq local tool calling](https://console.groq.com/docs/tool-use/local-tool-calling) · [Groq rate limits](https://console.groq.com/docs/rate-limits)

Stop with `docker compose stop`, or use `docker compose down` to remove the containers and network while preserving the named volumes. See the [demo walkthrough and test commands](docs/LOCAL_DEMO.md).

## Screenshots

Captured from the running local app with the fictional profile and the stored benchmark.

| Job Recommendations | Candidate Profile |
| --- | --- |
| ![Personalized internship results with ranking scores and match evidence](docs/assets/personalized-recommendations.webp) | ![Fictional profile with skills, preferences, and history](docs/assets/candidate-profile.webp) |

| Guided Career Assistant | Evaluation / Insights |
| --- | --- |
| ![Deterministic Guided Mode and real search results](docs/assets/guided-career-assistant.webp) | ![Retrieval benchmark comparison and provisional-label disclosure](docs/assets/evaluation-insights.webp) |

## Evaluation

The stored run has **28 queries**. Quality averages use the **24 queries with known relevant jobs**. The four coverage gaps are recorded separately.

| Method | Precision@5 | Recall@10 | nDCG@5 | MRR@10 |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 0.750 | 0.686 | 0.808 | 0.869 |
| Semantic | 0.792 | 0.737 | 0.821 | 0.875 |
| Hybrid RRF | 0.808 | 0.767 | 0.852 | 0.972 |

Hybrid led on the aggregate and fell below at least one baseline on seven queries. The catalog is synthetic, and the 316 provisional relevance judgments require independent human review. This small benchmark measures retrieval on the demo corpus. Real-world hiring success remains unmeasured. [Evaluation methodology, failure cases, and reproduction](docs/EVALUATION.md)

## Engineering highlights

- **One data store.** PostgreSQL holds transactional profile and job data and executes both `tsvector` and pgvector queries. This keeps eligibility predicates in the same database for both retrieval channels.
- **Rank fusion and eligibility.** RRF combines rank positions without mixing keyword and cosine score scales. Apply hard filters before the per-channel cutoff so ineligible jobs cannot crowd out eligible candidates.
- **Transparent reranking.** Combine normalized RRF, required-skill coverage, preferred-skill coverage, and preferred-role overlap. Return the individual scores and the underlying evidence.
- **Persistent preferences.** A profile change and its history events commit in one transaction. Docker volumes preserve PostgreSQL and the pinned model cache across restarts.
- **Local inference and evaluation.** The app runs the CPU retrieval model and deterministic Guided Mode without provider credentials. The benchmark measures ranked job IDs and filtering outcomes against an explicit fixture.

## Limitations and roadmap

Local mode uses a server-selected fictional identity. Public demo mode routes requests through Next.js to a token-protected FastAPI service backed by a separate, read-only PostgreSQL identity. It exposes synthetic catalog search, evaluation, and three read-only AI tools. Profile changes, PostgreSQL chat history, and the unrestricted local agent routes are absent from public mode. Public deployment requires the environment setup and release checks in the deployment guide. [Deployment guide](docs/DEPLOYMENT.md) · [Earlier release-readiness assessment](docs/RELEASE_READINESS.md)

Next steps include adding those safeguards, sourcing real listings, commissioning human relevance review, and evaluating an optional LLM provider. A cloud deployment follows security hardening. The project owner should choose a license before a public repository release.

## Developer documentation

- [Backend APIs, search, and native tooling](backend/README.md)
- [Frontend routes and native development](frontend/README.md)
- [Docker setup, walkthrough, and tests](docs/LOCAL_DEMO.md)
- [Architecture and failure handling](docs/ARCHITECTURE.md)
- [Evaluation methodology](docs/EVALUATION.md)
