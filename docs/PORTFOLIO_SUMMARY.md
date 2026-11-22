# RoleLens AI portfolio summary

## One-line description

RoleLens AI is a local career recommendation platform that combines keyword and semantic search with saved eligibility rules and explainable ranking.

## Recruiter summary

RoleLens AI helps a fictional candidate explore a synthetic job catalog by combining full-text search and local semantic embeddings. A saved profile supplies skills, role preferences, and mandatory requirements. Search filters ineligible jobs before ranking and explains why each recommendation appeared. The dashboard supports profile editing, change history, deterministic guided actions, and an evaluation view. On 24 covered synthetic queries, hybrid retrieval achieved mean nDCG@5 of 0.852, compared with 0.808 for keyword search. Four additional queries exposed catalog gaps. The Dockerized project runs locally, and its provisional relevance judgments require independent review. Live LLM conversations are disabled.

## Technical overview

Next.js validates local browser requests and attaches the configured fictional profile identity before calling FastAPI. PostgreSQL stores job records, profile preferences, change history, and pgvector embeddings. The lexical channel uses `ts_rank` on weighted full-text matches. The semantic channel computes exact cosine distance on 384-dimensional vectors generated using a pinned CPU MiniLM model. Both channels apply mandatory predicates before taking up to 40 candidates each. Reciprocal Rank Fusion combines their rank positions, then a deterministic reranker adds required-skill coverage, preferred-skill coverage, and role overlap. API responses include the visible scoring components and eligibility evidence.

Profile writes and change events commit together. Guided Mode calls the existing search and profile routes and explains returned evidence. A separate LangGraph path validates tool calls, scopes conversations to a profile and conversation pair, and persists checkpoints in PostgreSQL. Mocked provider responses verified tool and checkpoint behavior. The local app runs without live provider calls.

An offline benchmark compares the three retrieval methods using 28 queries and 316 provisional judgments. Quality aggregates cover the 24 queries with known relevant jobs. The stored report also records failures, four coverage gaps, and nine constraint cases with zero observed violations. FastAPI serves this artifact to Insights. Release QA separately measured a warmed median of 80.70 ms for personalized HTTP requests to the local Docker stack. These measurements describe a small synthetic corpus. Docker Compose preserves the database and model cache, and the local demo requires access controls, least-privilege credentials, and advisory remediation before public deployment.

## GitHub metadata draft

**Description** · Dockerized career recommendation demo with local embeddings, hybrid retrieval, explainable rankings, and a reproducible benchmark.

**Topics** · `fastapi`, `nextjs`, `postgresql`, `pgvector`, `sentence-transformers`, `semantic-search`, `hybrid-search`, `recommendation-system`, `langgraph`, `information-retrieval`, `docker-compose`

## Technical highlights and engineering challenges

- **Correctness under filtering.** Applying eligibility after truncation can hide real eligible matches. Both retrieval channels apply the same mandatory policy before the cutoff, and a dedicated benchmark case verifies that behavior.
- **Combining unlike retrieval scores.** RRF uses ranks, so full-text scores and cosine similarities can contribute without sharing a numeric scale. The final score exposes its component signals.
- **State that survives a restart.** A profile update and its event history commit together. The optional agent stores per-conversation checkpoints and guards against overlapping requests and replay of incomplete turns.
- **Evaluation evidence.** Insights exposes both aggregate gains and per-query failures. The benchmark run and warmed HTTP QA have separate timing scopes. [Architecture](ARCHITECTURE.md) · [Evaluation](EVALUATION.md) · [Release readiness](RELEASE_READINESS.md)

## Limitations and roadmap

The catalog and active demo identity are fictional. Labels are provisional, and the small corpus cannot establish hiring success or production capacity. Live chat provider access is deferred. The running app has a local-only trust model, and image advisories remain open.

Priorities are user authentication and per-profile authorization, least-privilege database access, and remediation of applicable image advisories. Follow-on work can add a real job data source, human-reviewed evaluation labels, and optional live provider testing. Public deployment follows the security and operational work. [Publication checklist](GITHUB_PUBLISH_CHECKLIST.md)
