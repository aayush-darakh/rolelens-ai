# RoleLens AI architecture

RoleLens AI uses a Next.js dashboard on Vercel, a FastAPI service on Render, and Neon PostgreSQL with pgvector. [The repository diagram](../README.md#architecture) shows the hosted request flow. [Backend API and implementation details](../backend/README.md) cover the lower-level contracts.

## Request flow and storage

| Flow | Implementation |
| --- | --- |
| Personalized search | Next.js validates the query, limit, and optional exclusion audit. Guest routes use the configured fictional profile. Protected routes resolve the candidate profile from the verified session. Both call the same retrieval and ranking services. |
| Profile and history | Private profile reads and writes use the candidate role and transaction-local account identity. FastAPI commits each changed preference and its history event together. The UI reads the newest history first. |
| Saved jobs, applications, and administration | Candidate operations use account ownership policies. Administrator routes use a separate login and role checks for catalog changes, candidate status operations, and audit reads. |
| Dashboard and Insights | The overview streams its shell while checking FastAPI and PostgreSQL. Insights streams a loading state while reading and validating the precomputed benchmark response. |
| Database and model | PostgreSQL holds the catalog, profiles, history, and LangGraph checkpoint tables. Compose persists the database and the pinned Hugging Face cache in separate named volumes. Alembic manages the application schema. |

## Embeddings and retrieval

The ingestion scripts load a deterministic synthetic catalog keyed by source and source job ID. Each job document combines title, description, and skill lists. Sentence Transformers in local development and the prepared ONNX model in the hosted backend produce normalized, 384-dimensional MiniLM embeddings. pgvector stores the vectors. Searchable content changes invalidate stored vectors. The batch script and administrator embedding action regenerate them.

The lexical channel ranks weighted PostgreSQL `tsvector` matches, with title receiving the highest weight. Semantic search ranks by exact cosine distance on valid embeddings from active jobs. Hybrid search retrieves up to 40 candidates per channel, merges matches by job UUID, and sums `1 / (60 + rank)` for each occurrence. Using ranks lets each channel retain its scoring scale.

Personalized search reads the candidate's saved profile. PostgreSQL applies mandatory eligibility rules for active status, work mode, location, and employment type **before** either channel's candidate cutoff. That ordering gives eligible jobs a chance to enter fusion. A nonempty constraint acts as an allowlist, and missing metadata fails the strict rule that needs it. Where the policy explicitly permits remote work alongside another mode, remote jobs are exempt from the location rule.

The service can enrich the query with up to two relevant preferred roles. After fusion, it reranks using 60% normalized RRF, 25% required-skill coverage, 10% preferred-skill coverage, and 5% preferred-role overlap. These weights are engineering choices for ordering demo results. Each result exposes the score components, matched and unlisted skills, role evidence, and satisfied constraints. An optional audit shows up to five excluded examples. Soft location, work mode, and employment preferences persist on the profile for future ranking work.

## Guided Assistant and LangGraph

Guided Mode runs in the frontend and calls the existing deterministic recommendation and profile routes. Its explanation action uses evidence from a returned job. Its current timeline lives in page state.

AI Conversation Mode uses Groq to choose a structured LangGraph tool. Server code validates the call and enforces the account scope. The candidate tool set includes search, profile lookup, match explanation, and explicit preference updates. The guest tool set permits the three read-only actions. Candidate conversations persist in an account-scoped PostgreSQL checkpoint schema. [Tool and conversation authorization](V2_AUTHORIZATION.md#candidate-assistant)

## Evaluation and recovery

The offline evaluation CLI runs the same retrieval services against a versioned relevance fixture and records ranked IDs, metrics, constraint checks, and provenance. FastAPI serves a validated copy of the artifact to Insights. [Evaluation methodology](EVALUATION.md)

FastAPI warms the CPU model before serving. Its liveness route stays available during a database outage and dependency checks and database-backed routes report sanitized failures. Next.js distinguishes a stopped API from an unavailable database and supports retries without fabricating results or confirming failed saves. [Verified failure and restart cases](RELEASE_READINESS.md#journey-verification)
