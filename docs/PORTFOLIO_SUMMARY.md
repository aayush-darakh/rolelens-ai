# RoleLens AI portfolio summary

## One-line description

RoleLens AI is a deployed career recommendation and application-tracking demo with hybrid search, explainable ranking, and private candidate workspaces.

## Recruiter summary

RoleLens AI helps candidates explore a synthetic job catalog and organize their search. It filters ineligible jobs before ranking and explains each recommendation using profile and skill evidence. Google sign-in opens private profiles, bookmarks, tracked applications, and assistant conversations. Guests can try search with a fictional profile. On 24 covered synthetic queries, hybrid retrieval achieved mean nDCG@5 of 0.852 compared with 0.808 for keyword search. Four additional queries exposed catalog gaps. [Live demo](https://rolelens-ai.vercel.app/)

## Technical overview

Next.js forwards server-validated requests to FastAPI. Guest traffic uses the fictional profile. Authenticated requests resolve a revocable session and set transaction-local ownership for PostgreSQL row-level security. Weighted full-text search and cosine similarity over 384-dimensional MiniLM embeddings share eligibility filters. Reciprocal Rank Fusion combines their rankings, then a deterministic reranker adds required-skill, preferred-skill, and role-match evidence.

Profile writes and change events commit together. Guided Mode uses deterministic search and profile operations. The Groq-backed LangGraph assistant validates tool calls and persists private candidate conversations in PostgreSQL. Separate database roles scope guest, candidate, checkpoint, and administrator access.

An offline benchmark compares the three retrieval methods using 28 queries and 316 provisional judgments. The stored report records ranking failures, four coverage gaps, and nine constraint cases with zero observed violations. Insights displays the same artifact. [Evaluation methodology](EVALUATION.md) · [V2 release verification](DEPLOYMENT.md#local-verification)

## GitHub metadata draft

**Description** · Dockerized career recommendation demo with local embeddings, hybrid retrieval, explainable rankings, and a reproducible benchmark.

**Topics** · `fastapi`, `nextjs`, `postgresql`, `pgvector`, `sentence-transformers`, `semantic-search`, `hybrid-search`, `recommendation-system`, `langgraph`, `information-retrieval`, `docker-compose`

## Technical highlights and engineering challenges

- **Correctness under filtering.** Applying eligibility after truncation can hide real eligible matches. Both retrieval channels apply the same mandatory policy before the cutoff, and a dedicated benchmark case verifies that behavior.
- **Combining unlike retrieval scores.** RRF uses ranks, so full-text scores and cosine similarities can contribute without sharing a numeric scale. The final score exposes its component signals.
- **State that survives a restart.** A profile update and its event history commit together. The optional agent stores per-conversation checkpoints and guards against overlapping requests and replay of incomplete turns.
- **Evaluation evidence.** Insights exposes both aggregate gains and per-query failures. The benchmark run and warmed HTTP QA have separate timing scopes. [Architecture](ARCHITECTURE.md) · [Evaluation](EVALUATION.md) · [Release readiness](RELEASE_READINESS.md)

## Limitations and roadmap

The catalog and guest profile are fictional. The provisional benchmark labels need independent review. The hosted backend is subject to free-tier cold starts, the AI assistant is rate-limited, and Google OAuth branding verification is pending. [Operating limits](DEPLOYMENT.md#free-tier-operating-limits)
