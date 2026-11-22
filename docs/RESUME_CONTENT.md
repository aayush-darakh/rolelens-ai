# RoleLens AI resume content

## Format A · Compact project entry

**RoleLens AI — Career recommendation platform**

Python, FastAPI, PostgreSQL, pgvector, Sentence Transformers, Next.js, TypeScript, Docker Compose

- Built a Dockerized recommendation app using PostgreSQL full-text search, local MiniLM embeddings, and Reciprocal Rank Fusion, with profile-aware reranking and per-result explanations.
- Measured mean nDCG@5 of **0.852** for hybrid retrieval, versus **0.808** keyword and **0.821** semantic, across **24 covered synthetic queries** with provisional relevance labels.
- Enforced mandatory rules before candidate selection, recorded profile changes transactionally, and verified the stack with **168 backend tests**, **14 frontend tests**, and **9 constraint cases** with zero observed violations.

## Format B · Detailed project entry

**RoleLens AI — Explainable, profile-aware career search**

FastAPI, SQLAlchemy, Alembic, PostgreSQL, pgvector, Sentence Transformers, LangGraph, Next.js, TypeScript, Docker Compose

- Unified weighted PostgreSQL text search and 384-dimensional local MiniLM retrieval with rank fusion over a catalog of **200 synthetic jobs**, including **180 active listings**.
- Applied saved eligibility rules before each channel’s cutoff and reranked eligible jobs with retrieval, skill, and role signals. Returned score components, skill evidence, and exclusion reasons. Observed **zero violations in 25 returned jobs** across **9 benchmark constraint cases**.
- Built a reproducible **28-query** benchmark and Insights dashboard. Reported hybrid nDCG@5 of **0.852** over **24 covered queries**, surfaced four coverage gaps, and disclosed the provisional judgment rubric.
- Delivered a local Dockerized Next.js and FastAPI workflow with transactional profile history, deterministic Guided Mode, and a separate LangGraph tool and PostgreSQL checkpoint path verified with mocked model responses.
- Verified **168 backend tests**, **14 frontend tests**, and restart and outage recovery. Measured **80.70 ms median** on **24 warmed personalized HTTP requests** in the local Docker QA run.

## Format C · Thirty-second interview pitch

“I built RoleLens AI, a local career recommendation app that combines PostgreSQL text search with MiniLM embeddings. It filters jobs by saved requirements before ranking them and explains each match using actual skill and profile data. I compared keyword, semantic, and hybrid retrieval on a synthetic benchmark and built an Insights page for both gains and failures. The guided assistant uses deterministic backend actions, so the demo works without paid model access.”

**Evidence for tailoring** · [Stored benchmark](../backend/evals/reports/latest.json) · [Evaluation scope](EVALUATION.md) · [Release tests and HTTP timings](RELEASE_READINESS.md)

Use the benchmark numbers as retrieval results under provisional judgments. The verified application is a local demo, and live LLM calls are disabled.
