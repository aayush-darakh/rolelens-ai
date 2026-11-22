import json
from math import log2
from uuid import UUID

import pytest
from sqlalchemy import select, text

from app.api import evaluation
from app.db.session import get_engine
from app.models import Job
from app.schemas.evaluation import EvaluationReport
from app.search import semantic
from evals import run_benchmark as benchmark
from evals.report import read_report, write_report
from evals.retrieval_eval import latency_summary, macro_average, retrieval_metrics


def test_metrics_match_a_manually_calculated_graded_ranking():
    judgments = {"gold": 3, "silver": 2, "bronze": 2, "partial": 1, "unretrieved": 3}
    ranked = ["unjudged", "partial", "silver", "gold", "bronze"]
    metrics = retrieval_metrics(ranked, judgments)
    dcg = 1 / log2(3) + 3 / 2 + 7 / log2(5) + 3 / log2(6)
    ideal = 7 + 7 / log2(3) + 3 / 2 + 3 / log2(5) + 1 / log2(6)
    assert metrics.precision_at_5 == 3 / 5
    assert metrics.recall_at_10 == 3 / 4
    assert metrics.ndcg_at_5 == pytest.approx(dcg / ideal)
    assert metrics.mrr_at_10 == 1 / 3
    assert retrieval_metrics(ranked, judgments) == metrics


def test_duplicate_ids_use_their_first_rank_and_unjudged_results_count_as_zero():
    actual = retrieval_metrics(["unjudged", "unjudged", "relevant", "relevant"], {"relevant": 2})
    assert actual.precision_at_5 == 0.2
    assert actual.recall_at_10 == 1
    assert actual.ndcg_at_5 == pytest.approx(1 / log2(3))
    assert actual.mrr_at_10 == 0.5


def test_empty_results_cutoffs_and_corpus_gaps():
    empty = retrieval_metrics([], {"known": 2})
    assert set(empty.model_dump().values()) == {0.0}
    beyond = retrieval_metrics([*(str(index) for index in range(10)), "known"], {"known": 3})
    assert beyond == empty
    gap = retrieval_metrics(["partial"], {"partial": 1})
    no_judgments = retrieval_metrics(["unjudged"], {})
    assert gap == no_judgments
    assert gap.ndcg_at_5 is None and gap.recall_at_10 is None
    assert gap.precision_at_5 == 0 and gap.mrr_at_10 == 0
    assert set(macro_average([]).model_dump().values()) == {None}


def test_latency_summary_uses_nearest_rank_and_minimum_sample_count():
    assert latency_summary([]).p50_ms is None
    assert latency_summary([2, 1]).p50_ms == 1.5
    assert latency_summary([2, 1]).p95_ms is None
    assert latency_summary(list(range(1, 21))).p95_ms == 19


def catalog_counts():
    with get_engine().connect() as connection:
        return tuple(connection.execute(text(
            "SELECT (SELECT count(*) FROM public.jobs), (SELECT count(*) FROM public.user_profiles), "
            "(SELECT count(*) FROM public.preference_events)"
        )).one())


@pytest.fixture
def generated_report(monkeypatch):
    engine = get_engine()
    with engine.connect() as connection:
        job_id = connection.scalar(select(Job.id).where(Job.source_job_id == "python-backend-01-01"))
    assert isinstance(job_id, UUID)
    vector = [1.0] + [0.0] * 383
    monkeypatch.setattr(benchmark, "encode_search_query", lambda query: vector)
    monkeypatch.setattr(semantic, "encode_search_query", lambda query: vector)

    def test_rank(db, method, query):
        if query == "Covered" and method == "hybrid":
            return [job_id]
        return []

    monkeypatch.setattr(benchmark, "rank", test_rank)
    fixture = {
        "version": "test-fixture", "source": "rolelens-synthetic", "label_status": "provisional",
        "label_author": "Codex", "review_required": True, "methodology": "Manually specified test judgment.",
        "queries": [
            {"id": "covered", "query": "Covered", "topic": "Test", "coverage_gap": None,
             "judgments": [{"source_job_id": "python-backend-01-01", "grade": 3, "rationale": "Cover the documented test case."}]},
            {"id": "gap", "query": "Gap", "topic": "Test", "coverage_gap": "No relevant listing", "judgments": []},
        ],
    }
    before = catalog_counts()
    report = benchmark.run_benchmark(engine, json.dumps(fixture).encode(), repeats=2)
    assert catalog_counts() == before
    return report


def test_benchmark_generates_a_valid_report_and_constraint_suite(generated_report, tmp_path):
    report = generated_report
    output = tmp_path / "latest.json"
    write_report(output, report)
    assert read_report(output) == report
    assert EvaluationReport.model_validate_json(output.read_bytes()) == report
    assert report.query_count == 2 and report.scored_query_count == 1
    assert report.methods["hybrid"].metrics.ndcg_at_5 == 1.0
    assert report.methods["hybrid"].latency.samples == 4
    assert report.analysis.hybrid_improved == ["covered"]
    assert report.analysis.disagreements == ["covered"]
    assert report.analysis.retrieval_misses[0].methods == ["keyword", "semantic"]
    assert report.analysis.coverage_gaps == ["gap"]
    assert report.queries[1].methods["hybrid"].metrics.ndcg_at_5 is None
    assert report.constraints.executed == report.constraints.passed == 9
    assert report.constraints.returned_jobs == 25
    assert report.constraints.violations == 0 and report.constraints.violation_rate == 0
    assert {case.id for case in report.constraints.cases} == {
        "remote", "internship", "onsite-city", "mixed", "unknown", "inactive", "empty", "update", "pre-limit",
    }


def test_report_api_serves_latest_file_read_only(client, generated_report, tmp_path, monkeypatch):
    output = tmp_path / "latest.json"
    monkeypatch.setattr(evaluation, "DEFAULT_REPORT_PATH", output)
    write_report(output, generated_report)
    response = client.get("/api/evaluation/report")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert EvaluationReport.model_validate(response.json()) == generated_report
    assert client.post("/api/evaluation/report").status_code == 405


@pytest.mark.parametrize("payload,status,code", [
    (None, 404, "report_missing"), ("{", 503, "report_invalid"), ("{\"methods\":{}}", 503, "report_invalid"),
])
def test_missing_and_malformed_reports_use_safe_responses(client, tmp_path, monkeypatch, payload, status, code):
    output = tmp_path / "latest.json"
    monkeypatch.setattr(evaluation, "DEFAULT_REPORT_PATH", output)
    if payload is not None:
        output.write_text(payload, encoding="utf-8")
    response = client.get("/api/evaluation/report")
    assert response.status_code == status
    assert response.json()["detail"]["code"] == code
    assert "latest.json" not in response.text
