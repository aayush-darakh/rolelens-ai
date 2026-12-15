# RoleLens AI resume content

## Format A · Compact project entry

**RoleLens AI — Career recommendation platform**

Python, FastAPI, PostgreSQL, pgvector, Sentence Transformers, Next.js, TypeScript, Docker Compose

- Built a Dockerized recommendation app using PostgreSQL full-text search, local MiniLM embeddings, and Reciprocal Rank Fusion, with profile-aware reranking and per-result explanations.
- Measured mean nDCG@5 of **0.852** for hybrid retrieval, versus **0.808** keyword and **0.821** semantic, across **24 covered synthetic queries** with provisional relevance labels.
- Enforced mandatory rules before candidate selection, recorded profile changes transactionally, and verified the v2 release with **223 backend tests** and **19 frontend tests**. The separate retrieval benchmark observed zero violations across **9 constraint cases**.

## Format B · Detailed project entry

**RoleLens AI — Explainable, profile-aware career search**

FastAPI, SQLAlchemy, Alembic, PostgreSQL, pgvector, Sentence Transformers, LangGraph, Next.js, TypeScript, Docker Compose

- Unified weighted PostgreSQL text search and 384-dimensional local MiniLM retrieval with rank fusion over a catalog of **200 synthetic jobs**, including **180 active listings**.
- Applied saved eligibility rules before each channel’s cutoff and reranked eligible jobs with retrieval, skill, and role signals. Returned score components, skill evidence, and exclusion reasons. Observed **zero violations in 25 returned jobs** across **9 benchmark constraint cases**.
- Built a reproducible **28-query** benchmark and Insights dashboard. Reported hybrid nDCG@5 of **0.852** over **24 covered queries**, surfaced four coverage gaps, and disclosed the provisional judgment rubric.
- Deployed Next.js and FastAPI with Google sign-in, restricted PostgreSQL roles, private application tracking, and LangGraph conversations backed by PostgreSQL checkpoints. Verified tool orchestration with simulated provider responses and ran a live Groq smoke test.
- Verified **223 backend tests** and **19 frontend tests** for the v2 release. An earlier local Docker QA run measured **80.70 ms median** across **24 warmed personalized HTTP requests**.

## Format C · Thirty-second interview pitch

“I built and deployed RoleLens AI, a career recommendation app that combines PostgreSQL text search with MiniLM embeddings. It filters jobs by saved requirements before ranking them and explains each match using skill and profile evidence. I compared keyword, semantic, and hybrid retrieval on a synthetic benchmark. Signed-in candidates have private profiles, saved jobs, and an application tracker, while guests can try the same search and Guided Mode with a fictional profile.”

**Evidence for tailoring** · [Stored benchmark](../backend/evals/reports/latest.json) · [Evaluation scope](EVALUATION.md) · [Release tests and HTTP timings](RELEASE_READINESS.md)

Use the benchmark numbers as retrieval results under provisional judgments. [Live demo](https://rolelens-ai.vercel.app/) · [V2 verification](DEPLOYMENT.md#local-verification)
