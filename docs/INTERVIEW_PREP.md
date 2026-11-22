# RoleLens AI interview preparation

Use these 29 questions to rehearse short, evidence-backed answers. Describe the system you can demonstrate, connect each design choice to a concrete failure mode, and give the scope of every measurement. [Architecture](ARCHITECTURE.md) · [Evaluation](EVALUATION.md) · [Release readiness](RELEASE_READINESS.md)

## Backend and data

### 1. Why did you use FastAPI?

FastAPI gave me typed HTTP contracts, Pydantic request validation, structured responses, and generated OpenAPI documentation in the same Python runtime as the embedding model and retrieval code. Its routers separate jobs, profiles, agent calls, and evaluation. The service layer can be called directly by tests and by the agent tools, which keeps ranking and profile behavior consistent across entry points.

### 2. How is a search request validated?

The browser calls a local Next.js route. It bounds the JSON body as it reads the stream and validates allowed fields, including the query and limit. The server attaches the configured demo UUID. FastAPI validates the typed request again before its service executes. A blank query fails before the browser sends a request, and invalid API inputs get validation responses. Host and origin checks narrow browser access in this local demo. Public use needs actual user authentication and authorization.

### 3. What happens during a personalized request?

The browser sends search input to `POST /api/recommendations` on Next.js. Next.js calls FastAPI's `POST /api/jobs/search/personalized` with the configured profile ID. The service reads the profile, builds eligibility predicates, retrieves and fuses candidates, then reranks and adds evidence. The client renders the structured result. PostgreSQL is the source of jobs and saved preferences. The UI never asks a language model to invent recommendations.

### 4. How do you manage schema and preference persistence?

PostgreSQL stores jobs, profiles, and preference events, with pgvector storing job vectors alongside metadata. Alembic `0001` creates the application tables, and `0002` adds the generated weighted search vector and an active-job GIN index. Ingestion identifies jobs by the source and its job ID. Profile updates lock the row, compute actual changes, and write the data and history in one transaction. An unchanged update creates no history event. The named PostgreSQL volume preserves the database across container replacement.

## Semantic and hybrid search

### 5. What is the embedding model doing?

Sentence Transformers `all-MiniLM-L6-v2` maps job documents and user queries into 384-dimensional vectors. The job document includes title, description, and skill lists. The same pinned model encodes queries and jobs on CPU. The output is normalized before storage or search. A change to searchable job content invalidates its stored vector, and the embedding job fills that gap. The model helps retrieve paraphrases and conceptual matches even when vocabulary differs.

### 6. What does pgvector compute, and what does the score mean?

The semantic query orders eligible vectors by exact cosine distance. The API reports similarity as `1 − distance`. For normalized vectors, cosine similarity measures directional alignment. It can rank a related job above one that merely repeats keywords, but it provides no evidence that a candidate meets a particular eligibility rule. The demo uses exact search on its small catalog. There is no deployed approximate-nearest-neighbor index.

### 7. How does lexical ranking work?

PostgreSQL builds an English `tsvector` on job rows. Title receives the highest weight, followed by required skills, preferred skills, and description. The query is bound as text, converted to lexemes, and safely quoted before forming an OR query. PostgreSQL filters with the text match operator and ranks using `ts_rank`. The active-job GIN index supports this search. It is useful for named tools and terminology that a semantic model might dilute.

### 8. How does hybrid retrieval combine candidates?

Each channel supplies up to 40 candidates. Fusion deduplicates by job UUID and sums `1 / (60 + rank)` for the lists where the job appears, with ranks starting at one. A job ranked second by keyword and fifth by semantic search receives `1/62 + 1/65`. A job absent from a channel receives no contribution from it. Hybrid can recover useful matches found by either channel and reward agreement. It can only reorder candidates that entered at least one list.

## Personalization and explanations

### 9. What is the difference between hard and soft preferences?

Hard preferences are eligibility rules for work mode, location, and employment type, in addition to active job status. Nonempty hard lists are allowlists. Missing data fails a strict rule when the rule needs that data. Saved candidate skills and preferred roles influence ranking. Soft location, work mode, and employment preferences are stored on the profile and do not currently change the score. A search query can influence relevance without overriding a saved hard requirement.

### 10. Why filter before taking the top candidates?

If the index returns the 40 highest-matching jobs first, they could all violate an internship rule. Filtering the list afterward can give an empty answer even when eligible internships exist lower in the full ranking. The service applies its SQL predicates before each channel's cutoff, then rechecks eligibility when reading current evidence for fused candidates. The benchmark has a targeted probe where the eligible job is outside both unfiltered top-40 lists and becomes available after prefiltering.

### 11. How do you compute and explain the final score?

The score uses 60% normalized RRF, 25% required-skill coverage, 10% preferred-skill coverage, and 5% preferred-role overlap. Normalization divides raw two-channel RRF by its theoretical maximum, `2/61`. The skills are compared as canonical sets. The typed response exposes those components, matched and unlisted skills, role evidence, and satisfied constraints. These are the same inputs the service uses to rank, and the score orders candidates for this request. It is never a hiring probability.

## Guided Mode and LangGraph

### 12. What does the LangGraph workflow do?

The graph has a planning node, a tool execution node, and a response node. The planner must propose one declared tool with valid arguments. Invalid arguments can trigger bounded replanning. Execution uses real application services, and the last node renders the reply from the structured tool outcome. The dashboard's Guided Mode independently calls deterministic recommendation and profile routes. Its timeline is page state. The local demo has no live conversation provider configured.

### 13. What tools exist, and how are writes controlled?

The tools are `search_jobs`, `get_profile`, `update_preferences`, and `explain_match`. The server scopes them to the active profile and validates arguments before dispatch. A preference update requires the original user message to explicitly authorize the relevant values and fields. A search can narrow the saved policy, and the additional policy is combined with the saved rules. An explanation uses a job named by the user or a job referenced in the conversation. These controls limit what a model proposal can cause.

### 14. What is checkpointed, and what happens after a failed turn?

The PostgreSQL checkpointer scopes each thread by profile and conversation UUID. The graph persists messages, job references in assistant responses, and turn completion state. Per-request planner scratch data and tool results live in the runtime context. PostgreSQL advisory locks keep two requests from executing the same conversation concurrently. Tests cover restoring a thread after a fresh FastAPI lifespan and rejecting incomplete histories, including a case where a tool write committed before the turn failed. A retry does not blindly replay an incomplete turn.

## Evaluation and infrastructure

### 15. What do the four retrieval metrics capture?

Precision@5 is the fraction of five positions occupied by grade 2 or 3 jobs. Recall@10 measures the share of the known relevant set found in the first ten. nDCG@5 uses graded relevance and discounts later positions, then divides by the ideal score. MRR@10 averages the reciprocal position of the first relevant result, with zero when no relevant result appears in the first ten. Together they describe top-of-list relevance, coverage of known positives, quality of ordering, and the rank of the first hit.

### 16. How did you handle corpus coverage and judgment bias?

The fixture contains 28 queries and 316 provisional Codex judgments on the active catalog. Four queries have no known grade 2 or 3 job, so quality averages equally weight the 24 covered queries. The gaps stay visible. Unjudged returned jobs are assigned grade zero, which can penalize genuinely relevant jobs that the fixture missed. A stronger follow-up would grade independently with multiple human reviewers, include a held-out catalog, and analyze disagreement before comparing rankers.

### 17. What do your latency numbers include?

The stored retrieval report executes three timed repeats of 28 queries per method with the CPU embedding model warm. Its median latencies are 5.35 ms keyword, 34.26 ms semantic, and 42.03 ms hybrid. The 65.56 ms hybrid p95 describes the tail of those 84 samples. Release QA separately timed 24 full personalized HTTP requests from the Windows host to Docker with the model warm. Its p50 was 80.70 ms and p95 was 235.18 ms. These measurements cover different inputs, layers, and overhead, and cold startup was reported separately.

### 18. How do the Docker images and model cache work?

The Python build stage installs dependencies into a virtual environment, which the slim backend runtime copies. The Node build stage uses `npm ci` and makes a standalone Next.js artifact. Its runtime copies the standalone server and static files. Both app containers run as non-root users. The backend warms a pinned CPU model in a named cache volume before Uvicorn serves traffic. Later starts can reuse the warmed files offline. The measured cached restart still took 119.7 seconds on the test host.

### 19. How do health checks and recovery work?

Compose waits for PostgreSQL health before starting the backend and for backend database health before starting the frontend. The API liveness route is separate from the dependency route, which checks connectivity and pgvector. The frontend can show a database problem while FastAPI is still reachable and can display explicit errors when FastAPI stops. Release QA tested both outages and recovery and fingerprinted jobs, embeddings, and checkpoint data after restarts.

## Questions an AI Engineering Interviewer May Challenge Me With

### 20. Why pgvector instead of a dedicated vector database such as Pinecone?

I needed vector retrieval and hard relational filters over the same job rows. PostgreSQL let me run text search, vector distance, transactional writes, and eligibility in one store. It avoids synchronizing a second index with every job or policy change for this demo. A dedicated vector service may make sense at larger scale or under different availability requirements. I would compare its filtered recall, latency, freshness, operational load, and cost using the same workload before changing the design.

### 21. Why use RRF instead of combining raw scores?

`ts_rank` and cosine similarity measure different signals on different scales. A weighted sum of raw scores can favor the channel with the wider numeric range without reflecting relevance. RRF uses positions and requires no score calibration. It discards score gaps, so it can treat a decisive first place and a narrow first place equally. Calibrated score fusion is a sensible alternative once independently judged validation data is available.

### 22. Why was hybrid slower?

It performs CPU query embedding, a vector search, a text search, and fusion. Keyword alone stays in PostgreSQL and skips embedding. The stored hybrid warm median was 42.03 ms, compared with 5.35 ms for keyword. The hybrid mean nDCG@5 rose from 0.808 to 0.852 on this fixture. In a larger system I would profile the components, test caching and bounded concurrency, and measure recall and tail latency before paying that cost for every query.

### 23. Are the relevance labels independently verified?

The 316 judgments are provisional and were supplied by Codex. They encode a consistent rubric and make the run reproducible, but incomplete positives and label bias can change the reported metrics. I would ask reviewers to grade catalog evidence before seeing a ranking, compare disagreement, and reserve an evaluation set before tuning weights. There is no independent evidence of hiring outcomes in this benchmark.

### 24. Where did hybrid perform worse?

For the responsive web internship query, semantic nDCG@5 was 0.675 and hybrid was 0.202. A plausible explanation is that fusion promoted jobs with agreement or text overlap at the expense of strong semantic ranks. The result demonstrates that the aggregate lead is compatible with losses on individual queries. I would inspect the per-channel lists and rubric before tuning and evaluate any change on a held-out set.

### 25. What happens with conflicting or impossible preferences?

The backend rejects a remote-only hard policy with a mandatory location because the policy exempts remote jobs from a location restriction. It asks the user to resolve the conflict instead of saving silently. A valid policy can still exclude the whole catalog. In the demo, saving a fictional allowed location produces zero jobs. The user can review or change the policy, and the app can show examples of exclusions. The system does not silently relax a mandatory rule to fill the page.

### 26. Why does the search engine work without OpenAI?

Text ranking is a PostgreSQL query, embeddings come from local MiniLM inference, and fusion, filtering, scoring, and explanations are deterministic service operations. Guided Mode calls those same services. Only the optional LangGraph planner needs a tool-capable chat provider. Live provider access is deferred, so the app demonstrates the complete search and profile workflow without using paid calls.

### 27. What exactly has been tested in the agent?

Tests supply mocked chat-model or provider responses and exercise graph routing, tool schemas, validated calls into real services, rejected writes, sanitized provider errors, and PostgreSQL persistence. They verify follow-up job references, conversation isolation, checkpoint restoration, and protection against replaying an incomplete turn. The verification supports claims about orchestration, persistence, and failure handling. Live accuracy, provider reliability, and unrestricted conversation quality remain unmeasured.

### 28. How would you support millions of jobs?

I would start with a representative workload and profile tokenization, query encoding, SQL plans, and database I/O. For vectors, I would test approximate indexes such as HNSW against exact results and measure filtered recall, especially when constraints are selective. I would evaluate incremental embedding workers, backpressure, and cache policies, and compare p95 under realistic concurrency. The current exact-search system and 200 synthetic jobs give me a correctness baseline. Production capacity remains unmeasured.

### 29. What prevents public deployment today?

The service uses one fictional identity and lacks multi-user authentication and per-resource authorization. The local database role is more privileged than a public app requires. A release also needs secure sessions, transport and proxy configuration, rate limits, monitoring, and remediation of applicable image advisories. The assembled backend image still needs a complete scan. Sharing source after owner approval is separate from exposing the running service. [Recorded readiness blockers](RELEASE_READINESS.md#public-deployment-requirements)
