import argparse
import json
import sys
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from time import perf_counter
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from pydantic_settings import SettingsError
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import EMBEDDING_MODEL_ID, EMBEDDING_MODEL_REVISION
from app.db.session import get_engine
from app.schemas.evaluation import (
    METHODS, Analysis, Corpus, EvaluationReport, Method, MethodEvaluation, Provenance,
    QueryEvaluation, QueryResult, RetrievalMiss,
)
from app.schemas.job import SYNTHETIC_SOURCE
from app.schemas.search import SearchRequest
from app.schemas.semantic import SemanticSearchRequest
from app.search.embeddings import EmbeddingError, encode_search_query
from app.search.hybrid import DEFAULT_CANDIDATE_LIMIT, search_hybrid
from app.search.lexical import search_lexical
from app.search.semantic import search_jobs
from evals.constraint_eval import CONSTRAINT_QUERY, evaluate_constraints
from evals.report import DEFAULT_FIXTURE_PATH, DEFAULT_REPORT_PATH, write_report
from evals.retrieval_eval import latency_summary, macro_average, retrieval_metrics
from typing import Literal

RESULT_LIMIT = 10
SIGNIFICANT_SPREAD = 0.20
EPSILON = 1e-12


class Judgment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_job_id: str = Field(min_length=1)
    grade: int = Field(ge=0, le=3, strict=True)
    rationale: str = Field(min_length=1)


class QuerySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1)
    query: str = Field(min_length=1, max_length=500)
    topic: str = Field(min_length=1)
    coverage_gap: str | None
    judgments: list[Judgment]

    @model_validator(mode="after")
    def check_labels(self):
        if (len({item.source_job_id for item in self.judgments}) != len(self.judgments)
            or bool(self.coverage_gap) == any(item.grade >= 2 for item in self.judgments)):
            raise ValueError("Duplicate or inconsistent judgments")
        return self


class Fixture(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: str
    source: str
    label_status: Literal["provisional"]
    label_author: Literal["Codex"]
    review_required: Literal[True]
    methodology: str
    queries: list[QuerySpec] = Field(min_length=1)

    @model_validator(mode="after")
    def check_fixture(self):
        if self.source != SYNTHETIC_SOURCE or len({query.id for query in self.queries}) != len(self.queries):
            raise ValueError("Unsupported fixture scope or duplicate query IDs")
        return self


def catalog_snapshot(db: Session, fixture: Fixture) -> tuple[Corpus, dict[UUID, str]]:
    catalog = db.execute(text(
        "SELECT id, source, source_job_id, is_active, "
        "(embedding IS NOT NULL AND vector_norm(embedding) > 0) AS has_embedding, "
        "(to_jsonb(job) - 'created_at' - 'updated_at')::text AS fingerprint_row "
        "FROM public.jobs job ORDER BY source, source_job_id"
    )).mappings().all()
    active = [row for row in catalog if row["is_active"]]
    known = {row["id"]: row["source_job_id"] for row in active}
    labeled = {judgment.source_job_id for query in fixture.queries for judgment in query.judgments}
    if not active or any(row["source"] != fixture.source for row in active) or not labeled <= set(known.values()):
        raise ValueError("The active database catalog does not match the fixture scope")
    return Corpus(total_jobs=len(catalog), active_jobs=len(active),
                  active_with_embeddings=sum(row["has_embedding"] for row in active),
                  catalog_sha256=sha256("\n".join(row["fingerprint_row"] for row in catalog).encode()).hexdigest()), known


def rank(db: Session, method: Method, query: str) -> list[UUID]:
    if method == "semantic":
        response = search_jobs(db, SemanticSearchRequest(query=query, limit=RESULT_LIMIT))
    elif method == "keyword":
        response = search_lexical(db, SearchRequest(query=query, limit=RESULT_LIMIT))
    else:
        response = search_hybrid(db, SearchRequest(query=query, limit=RESULT_LIMIT))
    return [item.job_id for item in response.results]


def evaluate_retrieval(db: Session, fixture: Fixture, known: dict[UUID, str], repeats: int):
    scores: list[QueryEvaluation] = []
    samples = {method: [] for method in METHODS}
    for index, spec in enumerate(fixture.queries):
        judgments = {item.source_job_id: item.grade for item in spec.judgments}
        results: dict[Method, QueryResult] = {}
        for repeat in range(repeats):
            start_index = (index + repeat) % len(METHODS)
            for method in METHODS[start_index:] + METHODS[:start_index]:
                start = perf_counter()
                ranked = rank(db, method, spec.query)
                samples[method].append((perf_counter() - start) * 1000)
                ranked_ids = [known[item] for item in ranked]
                if method not in results:
                    results[method] = QueryResult(metrics=retrieval_metrics(ranked_ids, judgments), ranked_ids=ranked_ids)
                elif results[method].ranked_ids != ranked_ids:
                    raise ValueError("Rankings changed within the benchmark snapshot")
        scores.append(QueryEvaluation(id=spec.id, query=spec.query, topic=spec.topic, coverage_gap=spec.coverage_gap,
                                      known_relevant=sum(grade >= 2 for grade in judgments.values()), methods=results))
    covered = [query for query in scores if not query.coverage_gap]
    methods = {
        method: MethodEvaluation(metrics=macro_average([query.methods[method].metrics for query in covered]),
                                 scored_queries=len(covered), latency=latency_summary(samples[method]))
        for method in METHODS
    }
    return scores, methods


def analyze_queries(queries: list[QueryEvaluation]) -> Analysis:
    improvements = []
    regressions = []
    disagreements = []
    misses = []
    gaps = []
    for query in queries:
        if query.coverage_gap:
            gaps.append(query.id)
            continue
        scores = [query.methods[method].metrics.ndcg_at_5 for method in METHODS]
        keyword, semantic, hybrid = scores
        assert keyword is not None and semantic is not None and hybrid is not None
        advantage = hybrid - max(keyword, semantic)
        if advantage > EPSILON:
            improvements.append((advantage, query.id))
        if advantage < -EPSILON:
            regressions.append((-advantage, query.id))
        spread = max(keyword, semantic, hybrid) - min(keyword, semantic, hybrid)
        if spread + EPSILON >= SIGNIFICANT_SPREAD:
            disagreements.append((spread, query.id))
        failed = [method for method in METHODS if query.methods[method].metrics.recall_at_10 == 0]
        if failed:
            misses.append(RetrievalMiss(query_id=query.id, methods=failed))

    def ordered(values: list[tuple[float, str]]) -> list[str]:
        return [query_id for _, query_id in sorted(values, key=lambda item: (-item[0], item[1]))]

    return Analysis(hybrid_improved=ordered(improvements), hybrid_regressed=ordered(regressions),
                    disagreements=ordered(disagreements), retrieval_misses=misses, coverage_gaps=gaps,
                    disagreement_threshold=SIGNIFICANT_SPREAD)


def run_benchmark(engine: Engine, fixture_data: bytes, repeats: int) -> EvaluationReport:
    if repeats < 1:
        raise ValueError("Repeats must be positive")
    fixture = Fixture.model_validate_json(fixture_data)
    # Loading and an inference warm-up happen before the timed service calls.
    vector = encode_search_query(CONSTRAINT_QUERY)
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection, Session(connection) as db:
        corpus, known = catalog_snapshot(db, fixture)
        postgres = db.scalar(text("SHOW server_version"))
        pgvector = db.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
        # Use the same warm-up query on each method to initialize database and SQLAlchemy execution paths.
        for method in METHODS:
            rank(db, method, CONSTRAINT_QUERY)
        queries, methods = evaluate_retrieval(db, fixture, known, repeats)
    return EvaluationReport(
        schema_version=1, generated_at=datetime.now(timezone.utc), query_count=len(queries),
        scored_query_count=sum(not query.coverage_gap for query in queries), corpus=corpus, methods=methods, queries=queries,
        constraints=evaluate_constraints(engine, vector), analysis=analyze_queries(queries),
        provenance=Provenance(
            fixture_version=fixture.version, fixture_sha256=sha256(fixture_data).hexdigest(), label_status=fixture.label_status,
            label_author=fixture.label_author, human_review_required=fixture.review_required,
            judgment_count=sum(len(item.judgments) for item in fixture.queries), label_methodology=fixture.methodology,
            embedding_model=EMBEDDING_MODEL_ID, embedding_revision=EMBEDDING_MODEL_REVISION,
            postgresql_version=postgres, pgvector_version=pgvector, result_limit=RESULT_LIMIT,
            hybrid_candidate_limit=DEFAULT_CANDIDATE_LIMIT, repeats=repeats, model_initialization_excluded=True,
            measurement_conditions=("Sequential in-process service calls against one PostgreSQL snapshot on the local machine. "
                                    "Includes query encoding where used, SQL, and result construction. Excludes initial model loading, "
                                    "method warm-ups, HTTP, and metric calculation. Method order rotates per query and repeat."),
            aggregation=("Equal weight per covered query; corpus gaps excluded from all aggregate metrics. "
                         "Coverage gaps have unavailable recall and nDCG. Unjudged results count as grade zero. "
                         "Latencies include all queries and repeats; p50 is the median and p95 uses nearest rank with at least 20 samples."),
        ),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the local RoleLens retrieval and constraint benchmark.")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    try:
        report = run_benchmark(get_engine(), args.fixture.read_bytes(), args.repeats)
        write_report(args.output, report)
    except EmbeddingError:
        print("Benchmark could not load or run the local embedding model.", file=sys.stderr)
        return 1
    except (OSError, SettingsError, SQLAlchemyError, ValidationError, ValueError, KeyError):
        print("Benchmark failed. Check the fixture, active catalog, PostgreSQL health, and output directory.", file=sys.stderr)
        return 1
    print(json.dumps({"queries": report.query_count, "scored_queries": report.scored_query_count,
                      "methods": {method: report.methods[method].model_dump() for method in METHODS},
                      "constraints_passed": report.constraints.passed, "constraint_cases": report.constraints.executed,
                      "constraint_violations": report.constraints.violations}, indent=2))
    return 0 if not report.constraints.failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
