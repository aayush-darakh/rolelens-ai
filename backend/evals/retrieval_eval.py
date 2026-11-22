from collections.abc import Iterable, Mapping, Sequence
from math import ceil, log2
from statistics import fmean, median

from app.schemas.evaluation import Latency, Metrics


def _dcg(grades: Iterable[int]) -> float:
    return sum((2**grade - 1) / log2(rank + 1) for rank, grade in enumerate(grades, start=1))


def retrieval_metrics(ranked_ids: Sequence[str], judgments: Mapping[str, int]) -> Metrics:
    """Deduplicate in retrieval order. Unjudged jobs have grade zero."""
    order = list(dict.fromkeys(ranked_ids))
    relevant = {job_id for job_id, grade in judgments.items() if grade >= 2}
    precision = sum(job_id in relevant for job_id in order[:5]) / 5
    retrieved_relevant = sum(job_id in relevant for job_id in order[:10])
    reciprocal_rank = next((1 / rank for rank, job_id in enumerate(order[:10], 1) if job_id in relevant), 0.0)
    # A gap has no fully relevant job. Partial matches are not an ideal benchmark for that intent.
    ideal = _dcg(sorted(judgments.values(), reverse=True)[:5]) if relevant else 0.0
    return Metrics(
        precision_at_5=precision,
        recall_at_10=retrieved_relevant / len(relevant) if relevant else None,
        ndcg_at_5=_dcg(judgments.get(job_id, 0) for job_id in order[:5]) / ideal if ideal else None,
        mrr_at_10=reciprocal_rank,
    )


def macro_average(scored_queries: Sequence[Metrics]) -> Metrics:
    """Average each available metric with equal weight per covered query."""
    rows = [metrics.model_dump() for metrics in scored_queries]
    means = {}
    for name in Metrics.model_fields:
        values = [row[name] for row in rows if row[name] is not None]
        means[name] = fmean(values) if values else None
    return Metrics(**means)


def latency_summary(samples: Sequence[float]) -> Latency:
    ordered = sorted(samples)
    n = len(ordered)
    return Latency(samples=n, p50_ms=median(ordered) if n else None,
                   p95_ms=ordered[ceil(0.95 * n) - 1] if n >= 20 else None)
