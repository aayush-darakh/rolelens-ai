# RoleLens AI

RoleLens AI is a live career-discovery and application-tracking demo. It combines keyword and semantic search with a private candidate profile, explains why each job ranks where it does, and helps candidates organize opportunities in one workspace.

**[Try the live demo](https://rolelens-ai.vercel.app/)** · [Explore as a guest](https://rolelens-ai.vercel.app/recommendations) · [View the benchmark](https://rolelens-ai.vercel.app/insights) · [Source code](https://github.com/aayush-darakh/rolelens-ai)

The job catalog contains **synthetic listings**. Public Google registration is available, and the guest workspace works without an account.

![RoleLens AI overview from the local fictional demo](docs/assets/overview.webp)

## The problem

A search result can match a candidate’s keywords while failing a mandatory location, work-mode, or employment requirement. RoleLens applies those rules before retrieval, combines complementary search methods, and shows the skills and preferences behind each result. It keeps saved jobs and application progress in the same workspace.

## Features

| Workspace | What you can do |
| --- | --- |
| Guest | Search the synthetic catalog with a fixed fictional profile, inspect ranking evidence and benchmark results, and try Guided Mode or the read-only AI assistant. |
| Candidate | Sign in with Google, complete or skip onboarding, edit skills and preferences, set eligibility filters, review preference history, and save or remove jobs. |
| Career Assistant | Use deterministic Guided Mode or Groq-powered AI Conversation Mode. Candidates can resume, rename, or delete their own saved conversations. |
| Application Tracker | Track catalog jobs or manually entered opportunities with statuses, dates, links, and notes. Applications are submitted through the employer’s own process. |
| Administrator | Review totals and audit events, create or edit catalog jobs, activate or deactivate listings, regenerate embeddings, and disable or reactivate candidate accounts. |
| Insights | Compare keyword, semantic, and hybrid retrieval with benchmark metrics, per-query failures, and eligibility checks. |
| Privacy | Review the privacy notice and delete a candidate account and its private records after a recent Google sign-in. |

## Architecture

```mermaid
flowchart LR
    Browser["Guest, candidate, or administrator"] --> Web["Next.js + Auth.js · Vercel"]
    Web <-->|Google OpenID Connect| Google["Google"]
    Web -->|Token-protected HTTPS| API["FastAPI · Render"]
    API -->|Verified TLS and scoped DB roles| DB[("Neon PostgreSQL + pgvector")]
    API --> Search["Eligibility, hybrid retrieval, reranking"]
    Search -->|Weighted text and vector search| DB
    Search --> Model["MiniLM · ONNX Runtime"]
    API --> Agent["LangGraph"]
    Agent -->|Tool selection| Groq["Groq"]
    Agent -->|Authorized tool execution| Search
    Agent -->|Private conversation checkpoints| DB
```

| Layer | Technology |
| --- | --- |
| Frontend and identity | Next.js, React, TypeScript, Tailwind CSS, Auth.js, Google OpenID Connect |
| Backend and data | Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, pgvector |
| Retrieval and AI | MiniLM embeddings, Sentence Transformers for the local dev stack, ONNX Runtime for the hosted image, LangGraph, Groq |
| Deployment | Docker Compose for local development, Vercel for Next.js, Render for FastAPI, Neon for PostgreSQL |

Vercel is the public application entry point. Next.js forwards data requests to the Render backend using separate server-only tokens for guest and authenticated traffic. Render’s Free HTTPS endpoint is internet-reachable and enforces token checks on data routes. The backend connects to Neon using hostname-verified TLS. [Deployment and rollback runbook](docs/DEPLOYMENT.md)

### Authentication, authorization, and isolation

Auth.js uses Google OpenID Connect. RoleLens identifies accounts by the verified Google subject and assigns the candidate role on registration. The browser holds a secure, HttpOnly cookie with an opaque session reference. FastAPI checks the persisted session, expiry, account status, and role on protected requests. Administrator promotion uses a restricted operator command and records an audit event.

PostgreSQL row-level security scopes profiles, preference history, saved jobs, application records, and conversation data to the authenticated candidate. FastAPI sets the account context within each database transaction, so connection reuse clears the request’s identity. Separate database roles handle guest reads, session and account operations, candidate data, checkpoints, and administration. The guest reader is limited to the fictional profile and synthetic catalog. [Authentication](docs/V2_AUTH.md) · [Database authorization](docs/V2_AUTHORIZATION.md)

### Search and ranking

1. **Filter for eligibility.** Active status, mandatory work mode, location, and employment-type constraints are applied before either search channel cuts its results.
2. **Retrieve from two channels.** PostgreSQL weighted full-text search emphasizes title matches. Semantic search compares 384-dimensional MiniLM embeddings by cosine distance using pgvector.
3. **Fuse ranks.** Reciprocal Rank Fusion sums `1 / (60 + rank)` across channels, allowing text and vector hits to contribute without mixing their score scales.
4. **Personalize and explain.** A deterministic reranker combines normalized RRF with required-skill coverage, preferred-skill coverage, and preferred-role overlap. Results show score components, matched skills, missing required skills, and eligibility evidence.

[Retrieval design and failure handling](docs/ARCHITECTURE.md)

### LangGraph assistant

Groq proposes a structured tool call. LangGraph validates it and runs the corresponding server-side operation under the current role and account context.

| Tool | Purpose |
| --- | --- |
| `search_jobs` | Retrieve personalized job recommendations with eligibility rules applied. |
| `get_profile` | Read the current candidate or fictional guest profile. |
| `explain_match` | Explain a job explicitly identified in the request or referenced by earlier results. |
| `update_preferences` | Update the candidate’s own preferences when the original message explicitly names the fields and values. The write and its history commit together. |

The guest AI assistant has the three read-only tools. Private candidate conversations use PostgreSQL-backed checkpoints. Guided Mode calls the existing application services and works without Groq. AI Conversation Mode sends the message and relevant conversation and profile context to Groq. [Privacy notice](https://rolelens-ai.vercel.app/privacy)

## Run locally

Start with Docker Desktop in Linux-container mode. Reserve ports 3000, 8000, and 5433. A fresh checkout needs access to package registries and Hugging Face for the pinned model.

```powershell
git clone https://github.com/aayush-darakh/rolelens-ai.git
Set-Location rolelens-ai
Copy-Item .env.example .env
```

Replace the example PostgreSQL password, then follow [first-time demo setup](docs/LOCAL_DEMO.md#first-time-setup) to start PostgreSQL and FastAPI, apply Alembic migrations, seed the synthetic catalog, generate embeddings, and create a fictional profile. After saving its UUID, start the dashboard from the runbook and open [localhost:3000](http://localhost:3000). For Google sign-in, follow [native v2 authentication setup](docs/V2_AUTH.md#isolated-local-setup) and [restricted role and checkpoint provisioning](docs/V2_AUTHORIZATION.md#isolated-development-setup) against a separate local database migrated to `0010`.

| Configuration | Settings and example values |
| --- | --- |
| Local PostgreSQL and guest profile | `POSTGRES_PASSWORD=<local-password>`, `ROLELENS_DEMO_PROFILE_ID=<fictional-profile-uuid>` in the root `.env`. |
| Optional AI Conversation Mode | `ROLELENS_LLM_API_KEY=<groq-key>`, `ROLELENS_AGENT_DEMO_PROFILE_ID=<fictional-profile-uuid>`, `ROLELENS_AGENT_MODEL=openai/gpt-oss-120b`, `ROLELENS_LLM_BASE_URL=https://api.groq.com/openai/v1`. |
| Google sign-in and service authentication | `ROLELENS_AUTH_ENABLED=1` and the same `ROLELENS_AUTH_SERVICE_TOKEN=<64-lowercase-hex-characters>` on both services. In `frontend/.env.local`, set `AUTH_URL=http://localhost:3000`, `BACKEND_BASE_URL=http://127.0.0.1:8000`, `AUTH_SECRET=<independent-random-secret>`, `AUTH_GOOGLE_ID=<google-client-id>`, and `AUTH_GOOGLE_SECRET=<google-client-secret>`. |
| Restricted FastAPI database roles | `ROLELENS_AUTH_DB_PASSWORD`, `ROLELENS_CANDIDATE_DB_PASSWORD`, `ROLELENS_CHECKPOINT_DB_PASSWORD`, and `ROLELENS_ADMIN_DB_PASSWORD` each take their own `<role-password>`. |

Use the [.env template](.env.example) and [frontend env template](frontend/.env.example). Keep secrets in ignored local files or the hosting secret store. The operator credential belongs in a private provisioning shell.

## Evaluation and verification

The checked-in benchmark has 28 synthetic queries. Aggregate ranking metrics use the 24 queries with known relevant jobs. The remaining four document catalog coverage gaps.

| Retrieval method | Precision@5 | Recall@10 | nDCG@5 | MRR@10 |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 0.750 | 0.686 | 0.808 | 0.869 |
| Semantic | 0.792 | 0.737 | 0.821 | 0.875 |
| Hybrid RRF | 0.808 | 0.767 | 0.852 | 0.972 |

Hybrid leads on the aggregate and falls behind at least one baseline on seven queries. The benchmark uses provisional relevance labels. [Methodology, failure cases, and reproduction](docs/EVALUATION.md)

- **Automated v2 release checks.** 223 backend tests and 19 frontend tests passed. ESLint, TypeScript, and the Next.js production build passed. The backend suite included real PostgreSQL restricted-role checks, multi-user isolation, and account erasure. OAuth and provider interactions in these automated tests were simulated.
- **Browser and migration checks.** Local Chrome checks covered guest, candidate, and admin flows at desktop and mobile widths. Clean installation and a v1 upgrade reached Alembic `0010` without schema drift. The production migration preserved 200 jobs, 200 embeddings, 180 active jobs, and the fictional guest profile.
- **Live checks.** Real Google sign-in and candidate workflows were manually verified with two accounts. A production administrator promotion was verified through the restricted operator, session revocation, and its audit event. Public registration and guest recommendations are live. [Release verification notes](docs/DEPLOYMENT.md#local-verification)

## Known limitations

- **Synthetic catalog.** Job recommendations demonstrate retrieval and decision support. Real hiring outcomes and production-scale performance remain unmeasured.
- **Free-tier cold starts.** Render can spin down after inactivity. Search and AI requests can time out while the service wakes. [Render Free limitations](https://render.com/docs/free)
- **AI quotas.** The single backend worker allows one inference at a time, with 4 turns per minute and 60 per day shared across guest and candidate chat. Each candidate has a limit of 2 turns per minute and 12 per day. The counters reset on restart, and Groq applies its own provider quotas. Guided Mode remains available when Groq is unavailable. [Groq limits](https://console.groq.com/docs/rate-limits)
- **Google branding.** Public registration works. Google OAuth branding verification is pending, so the consent screen may show provisional branding.

## Screenshots

These captures use the local fictional demo.

| Recommendations | Guided Assistant |
| --- | --- |
| ![Synthetic job recommendations with scores and evidence](docs/assets/personalized-recommendations.webp) | ![Deterministic Guided Mode showing search results](docs/assets/guided-career-assistant.webp) |

[Local demo walkthrough](docs/LOCAL_DEMO.md) · [Technical interview notes](docs/INTERVIEW_PREP.md) · [MIT License](LICENSE)
