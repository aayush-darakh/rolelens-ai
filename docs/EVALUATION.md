# Retrieval evaluation

The [stored JSON report](../backend/evals/reports/latest.json) compares keyword, semantic, and hybrid search on the same 180 active jobs from the [synthetic catalog](../backend/data/synthetic_jobs.json). The [relevance fixture](../backend/evals/relevance.json) contains 28 information needs and 316 provisional Codex judgments keyed by stable source job ID. Relevance grades range from 0 (irrelevant) to 3 (highly relevant), with grades 2 and 3 considered relevant for binary metrics. Unjudged results contribute grade 0.

| Metric | Interpretation |
| --- | --- |
| Precision@5 | Relevant jobs divided by five positions. |
| Recall@10 | Share of known relevant jobs retrieved in the first ten positions. |
| nDCG@5 | Discounted gain from graded relevance at the first five positions, normalized by ideal ordering. |
| MRR@10 | Mean reciprocal position of the first relevant job in the first ten results. |

Each macro-average weights the 24 covered queries equally. Four queries lack a grade 2 or 3 job in the active catalog. They remain visible in per-query and latency results, with recall and nDCG marked unavailable. The gaps cover RAG with citations, LangGraph with checkpoints, LLM chat fine-tuning and serving, and automotive embedded Rust.

## Results and failure cases

| Method | Precision@5 | Recall@10 | nDCG@5 | MRR@10 |
| --- | ---: | ---: | ---: | ---: |
| Keyword | 0.750 | 0.686 | 0.808 | 0.869 |
| Semantic | 0.792 | 0.737 | 0.821 | 0.875 |
| Hybrid RRF | 0.808 | 0.767 | 0.852 | 0.972 |

Hybrid beat both baselines on three queries and fell below at least one baseline on seven. Keyword missed every known relevant job in the top ten for the ambiguous model-platform query, while hybrid had the strongest nDCG for that case. For responsive web internships, semantic nDCG@5 was 0.675 and hybrid was 0.202. Across nine separate constraint cases, the benchmark observed zero violations in 25 returned jobs.

These measurements describe a small synthetic corpus and a provisional, incomplete judgment set. For independent human review, grade relevant active catalog jobs without looking at the retrieval results, record the rationale, and reconcile disagreements before publishing a revised fixture. The benchmark measures retrieval and filtering. Hiring outcomes, live LLM quality, and real-user scalability are outside its scope.

## Reproduce the benchmark

Apply the migrations and load the synthetic jobs and their embeddings first. With the Docker backend running and its model cached, run the benchmark from the project root. An explicit output path keeps the shipped artifact available for comparison.

```powershell
docker compose exec -T -e HF_HUB_OFFLINE=1 backend python -m evals.run_benchmark --output /tmp/rolelens-benchmark.json
if (!(Test-Path -LiteralPath backend/.cache)) { New-Item -ItemType Directory -Path backend/.cache | Out-Null }
docker compose cp backend:/tmp/rolelens-benchmark.json ./backend/.cache/rolelens-benchmark.json
```

The CLI defaults to three timing repeats over the checked-in fixture with limit 10. Provenance includes fixture and catalog fingerprints, database and model versions, and retrieval limits. A fresh seed uses new database IDs, so tied results can follow a different order. Latency also depends on the host and cache state. The Insights page renders `GET /api/evaluation/report`, which reads the artifact packaged in the backend image. [Benchmark CLI and report details](../backend/README.md#retrieval-evaluation-and-benchmarking)

The portfolio verification reran the CLI offline and copied its output to the ignored cache. It reproduced the displayed quality metrics to three decimals and passed all nine constraint cases. The checked-in artifact still supplies the reported timings.
