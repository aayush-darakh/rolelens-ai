from math import isclose
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

Method = Literal["keyword", "semantic", "hybrid"]
METHODS: tuple[Method, ...] = ("keyword", "semantic", "hybrid")
Rate = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
Count = Annotated[int, Field(ge=0, strict=True)]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Milliseconds = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class EvaluationData(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Metrics(EvaluationData):
    precision_at_5: Rate | None
    recall_at_10: Rate | None
    ndcg_at_5: Rate | None
    mrr_at_10: Rate | None


class QueryResult(EvaluationData):
    metrics: Metrics
    ranked_ids: list[str] = Field(max_length=10)


class QueryEvaluation(EvaluationData):
    id: str
    query: str
    topic: str
    coverage_gap: str | None
    known_relevant: Count
    methods: dict[Method, QueryResult]

    @model_validator(mode="after")
    def check_query(self):
        if set(self.methods) != set(METHODS) or bool(self.coverage_gap) != (self.known_relevant == 0):
            raise ValueError("Inconsistent query coverage or missing retrieval method")
        for result in self.methods.values():
            metrics = result.metrics
            if metrics.precision_at_5 is None or metrics.mrr_at_10 is None:
                raise ValueError("Per-query precision and reciprocal rank must be available")
            if self.coverage_gap:
                if metrics.recall_at_10 is not None or metrics.ndcg_at_5 is not None or metrics.precision_at_5 or metrics.mrr_at_10:
                    raise ValueError("Queries without relevant jobs cannot receive coverage metrics")
            elif metrics.recall_at_10 is None or metrics.ndcg_at_5 is None:
                raise ValueError("Queries with relevant jobs must receive coverage metrics")
        return self


class Latency(EvaluationData):
    samples: Count
    p50_ms: Milliseconds | None
    p95_ms: Milliseconds | None


class MethodEvaluation(EvaluationData):
    metrics: Metrics
    scored_queries: Count
    latency: Latency


class Corpus(EvaluationData):
    total_jobs: Count
    active_jobs: Count
    active_with_embeddings: Count
    catalog_sha256: Digest


class Provenance(EvaluationData):
    fixture_version: str
    fixture_sha256: Digest
    label_status: Literal["provisional"]
    label_author: Literal["Codex"]
    human_review_required: Literal[True]
    judgment_count: Count
    label_methodology: str
    embedding_model: str
    embedding_revision: str
    postgresql_version: str
    pgvector_version: str
    result_limit: Literal[10]
    hybrid_candidate_limit: Count
    repeats: Count
    model_initialization_excluded: Literal[True]
    measurement_conditions: str
    aggregation: str


class ConstraintCase(EvaluationData):
    id: str
    name: str
    passed: bool
    returned_jobs: Count
    violations: Count
    evidence: str


class ConstraintEvaluation(EvaluationData):
    cases: list[ConstraintCase]
    executed: Count
    passed: Count
    failed: Count
    returned_jobs: Count
    violations: Count
    violation_rate: Rate | None

    @model_validator(mode="after")
    def check_counts(self):
        n = self.returned_jobs
        if (self.executed != len(self.cases) or self.passed != sum(case.passed for case in self.cases)
            or self.failed != self.executed - self.passed or n != sum(case.returned_jobs for case in self.cases)
            or self.violations != sum(case.violations for case in self.cases)
            or any(case.violations > case.returned_jobs or (case.passed and case.violations) for case in self.cases)
            or len({case.id for case in self.cases}) != self.executed
            or (n and (self.violation_rate is None or not isclose(self.violation_rate, self.violations / n)))
            or (not n and self.violation_rate is not None)):
            raise ValueError("Inconsistent constraint evaluation counts")
        return self


class RetrievalMiss(EvaluationData):
    query_id: str
    methods: list[Method]


class Analysis(EvaluationData):
    hybrid_improved: list[str]
    hybrid_regressed: list[str]
    disagreements: list[str]
    retrieval_misses: list[RetrievalMiss]
    coverage_gaps: list[str]
    disagreement_threshold: Rate


class EvaluationReport(EvaluationData):
    schema_version: Literal[1]
    generated_at: AwareDatetime
    query_count: Count
    scored_query_count: Count
    corpus: Corpus
    provenance: Provenance
    methods: dict[Method, MethodEvaluation]
    queries: list[QueryEvaluation]
    constraints: ConstraintEvaluation
    analysis: Analysis

    @model_validator(mode="after")
    def check_report(self):
        query_ids = {query.id for query in self.queries}
        gaps = {query.id for query in self.queries if query.coverage_gap}
        covered = query_ids - gaps
        analysis = self.analysis
        if (not self.query_count or self.query_count != len(self.queries) or self.query_count != len(query_ids)
            or self.scored_query_count != len(covered) or set(self.methods) != set(METHODS)
            or not 0 <= self.corpus.active_with_embeddings <= self.corpus.active_jobs <= self.corpus.total_jobs
            or set(analysis.coverage_gaps) != gaps
            or not set(analysis.hybrid_improved + analysis.hybrid_regressed + analysis.disagreements) <= covered
            or any(miss.query_id not in covered or not miss.methods for miss in analysis.retrieval_misses)
            or not self.provenance.repeats):
            raise ValueError("Inconsistent report coverage or methodology")
        for method in self.methods.values():
            latency = method.latency
            if (method.scored_queries != len(covered) or latency.samples != self.query_count * self.provenance.repeats
                or latency.p50_ms is None or (latency.samples >= 20) != (latency.p95_ms is not None)
                or (latency.p95_ms is not None and latency.p95_ms < latency.p50_ms)
                or any((value is None) != (not covered) for value in method.metrics.model_dump().values())):
                raise ValueError("Inconsistent method summary")
        return self
