# RoleLens AI architecture

RoleLens AI uses a browser dashboard, a FastAPI service, and PostgreSQL with pgvector. [The repository diagram](../README.md#architecture) shows the active local request path and the provider-disabled LangGraph branch. [Backend API and implementation details](../backend/README.md) cover the lower-level contracts.

## Request flow and storage

| Flow | Implementation |
| --- | --- |
| Personalized search | The browser submits query, limit, and an optional exclusion-audit flag to Next.js. The server validates the request, selects the configured fictional UUID, and calls `POST /api/jobs/search/personalized` in FastAPI. |
| Profile and history | Next.js attaches the same server-selected UUID to upstream profile requests. FastAPI commits each profile change and its audit events in one transaction. The UI reads the newest history first. An unchanged save produces no event. |
| Dashboard and Insights | The overview streams its shell while checking FastAPI and PostgreSQL. Insights streams a loading state while reading and validating the precomputed benchmark response. |
| Database and model | PostgreSQL holds the catalog, profiles, history, and LangGraph checkpoint tables. Compose persists the database and the pinned Hugging Face cache in separate named volumes. Alembic manages the application schema. |

## Embeddings and retrieval

The ingestion scripts load a deterministic synthetic catalog keyed by source and source job ID. Each job document combines title, description, and skill lists. A CPU Sentence Transformers model converts job documents and search queries into normalized, 384-dimensional MiniLM embeddings. Embeddings are stored in pgvector. Changes to searchable job content invalidate the corresponding stored vector, and the batch script fills missing vectors or replaces invalid ones.

The lexical channel ranks weighted PostgreSQL `tsvector` matches, with title receiving the highest weight. Semantic search ranks by exact cosine distance on valid embeddings from active jobs. Hybrid search retrieves up to 40 candidates per channel, merges matches by job UUID, and sums `1 / (60 + rank)` for each occurrence. Using ranks lets each channel retain its scoring scale.

Personalized search reads the candidate's saved profile. PostgreSQL applies mandatory eligibility rules for active status, work mode, location, and employment type **before** either channel's candidate cutoff. That ordering gives eligible jobs a chance to enter fusion. A nonempty constraint acts as an allowlist, and missing metadata fails the strict rule that needs it. Where the policy explicitly permits remote work alongside another mode, remote jobs are exempt from the location rule.

The service can enrich the query with up to two relevant preferred roles. After fusion, it reranks using 60% normalized RRF, 25% required-skill coverage, 10% preferred-skill coverage, and 5% preferred-role overlap. These weights are engineering choices for ordering demo results. Each result exposes the score components, matched and unlisted skills, role evidence, and satisfied constraints. An optional audit shows up to five excluded examples. Soft location, work mode, and employment preferences persist on the profile for future ranking work.

## Guided Assistant and LangGraph

Guided Mode runs in the frontend and calls the existing deterministic recommendation and profile routes. Its explanation action uses evidence from a returned job. Its current timeline lives in page state.

The backend also implements a LangGraph conversation graph with structured tools and a PostgreSQL checkpoint store. It can reuse profile and job services and persist conversation state when configured with a provider. The local Docker demo leaves live provider access disabled and continues to support search, editing, and Insights.

## Evaluation and recovery

The offline evaluation CLI runs the same retrieval services against a versioned relevance fixture and records ranked IDs, metrics, constraint checks, and provenance. FastAPI serves a validated copy of the artifact to Insights. [Evaluation methodology](EVALUATION.md)

FastAPI warms the CPU model before serving. Its liveness route stays available during a database outage and dependency checks and database-backed routes report sanitized failures. Next.js distinguishes a stopped API from an unavailable database and supports retries without fabricating results or confirming failed saves. [Verified failure and restart cases](RELEASE_READINESS.md#journey-verification)
