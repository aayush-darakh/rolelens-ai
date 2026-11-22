import type { BackendResult } from "@/lib/backend";

export const retrievalMethods = ["keyword", "semantic", "hybrid"] as const;
export type Method = typeof retrievalMethods[number];
export const metricNames = ["precision_at_5", "recall_at_10", "ndcg_at_5", "mrr_at_10"] as const;
type Metrics = Record<typeof metricNames[number], number | null>;

type QueryEvaluation = {
  id: string; query: string; topic: string; coverage_gap: string | null; known_relevant: number;
  methods: Record<Method, { metrics: Metrics; ranked_ids: string[] }>;
};

type ConstraintCase = { id: string; name: string; passed: boolean; returned_jobs: number; violations: number; evidence: string };
type MethodEvaluation = {
  metrics: Metrics; scored_queries: number; latency: { samples: number; p50_ms: number | null; p95_ms: number | null };
};

export type EvaluationReport = {
  schema_version: 1; generated_at: string; query_count: number; scored_query_count: number;
  corpus: { active_jobs: number; total_jobs: number; active_with_embeddings: number; catalog_sha256: string };
  provenance: {
    fixture_version: string; fixture_sha256: string; label_status: "provisional"; label_author: "Codex";
    human_review_required: true; judgment_count: number; label_methodology: string;
    embedding_model: string; embedding_revision: string; postgresql_version: string; pgvector_version: string;
    result_limit: 10; hybrid_candidate_limit: number; repeats: number; model_initialization_excluded: true;
    measurement_conditions: string; aggregation: string;
  };
  methods: Record<Method, MethodEvaluation>;
  queries: QueryEvaluation[];
  analysis: {
    hybrid_improved: string[]; hybrid_regressed: string[]; coverage_gaps: string[]; disagreements: string[];
    retrieval_misses: { query_id: string; methods: Method[] }[]; disagreement_threshold: number;
  };
  constraints: { cases: ConstraintCase[]; executed: number; passed: number; failed: number;
    returned_jobs: number; violations: number; violation_rate: number | null };
};

function object(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function string(value: unknown): value is string { return typeof value === "string" && value.trim().length > 0; }
function strings(value: unknown): value is string[] { return Array.isArray(value) && value.every(string); }
function count(value: unknown): value is number { return typeof value === "number" && Number.isSafeInteger(value) && value >= 0; }
function numeric(value: unknown): value is number { return typeof value === "number" && Number.isFinite(value) && value >= 0; }
function rate(value: unknown): value is number { return numeric(value) && value <= 1; }
function digest(value: unknown): value is string { return typeof value === "string" && /^[a-f0-9]{64}$/.test(value); }
function metrics(value: unknown): value is Metrics {
  return object(value) && metricNames.every((metric) => value[metric] === null || rate(value[metric]));
}

function methodMap<T>(value: unknown, isValue: (item: unknown) => item is T): value is Record<Method, T> {
  return object(value) && Object.keys(value).length === retrievalMethods.length && retrievalMethods.every((method) => isValue(value[method]));
}

function methodEvaluation(value: unknown): value is MethodEvaluation {
  if (!object(value) || !object(value.latency) || !metrics(value.metrics) || !count(value.scored_queries)) return false;
  const { samples, p50_ms, p95_ms } = value.latency;
  return count(samples) && numeric(p50_ms) && (samples >= 20 ? numeric(p95_ms) && p95_ms >= p50_ms : p95_ms === null);
}

function queryResult(value: unknown): value is QueryEvaluation["methods"][Method] {
  return object(value) && metrics(value.metrics) && strings(value.ranked_ids) && value.ranked_ids.length <= 10;
}

function queryEvaluation(value: unknown): value is QueryEvaluation {
  return object(value) && string(value.id) && string(value.query) && string(value.topic) && count(value.known_relevant)
    && (value.coverage_gap === null ? value.known_relevant > 0 : string(value.coverage_gap) && value.known_relevant === 0)
    && methodMap(value.methods, queryResult);
}

function constraintCase(value: unknown): value is ConstraintCase {
  return object(value) && string(value.id) && string(value.name) && typeof value.passed === "boolean" && string(value.evidence)
    && count(value.returned_jobs) && count(value.violations) && value.violations <= value.returned_jobs;
}

function constraints(value: unknown): value is EvaluationReport["constraints"] {
  if (!object(value) || !Array.isArray(value.cases) || !value.cases.every(constraintCase) || !count(value.executed)
    || !count(value.passed) || !count(value.failed) || !count(value.returned_jobs) || !count(value.violations)) return false;
  return value.executed === value.cases.length && value.passed + value.failed === value.executed
    && value.passed === value.cases.filter((item) => item.passed).length
    && value.returned_jobs === value.cases.reduce((total, item) => total + item.returned_jobs, 0)
    && value.violations === value.cases.reduce((total, item) => total + item.violations, 0)
    && (value.returned_jobs ? rate(value.violation_rate) && value.violation_rate === value.violations / value.returned_jobs : value.violation_rate === null);
}

function provenance(value: unknown): value is EvaluationReport["provenance"] {
  return object(value) && value.label_status === "provisional" && value.label_author === "Codex" && value.human_review_required === true
    && value.model_initialization_excluded === true && value.result_limit === 10 && string(value.fixture_version) && digest(value.fixture_sha256)
    && count(value.judgment_count) && count(value.hybrid_candidate_limit) && count(value.repeats) && value.repeats > 0
    && [value.label_methodology, value.embedding_model, value.embedding_revision, value.postgresql_version, value.pgvector_version,
      value.measurement_conditions, value.aggregation].every(string);
}

function analysis(value: unknown, covered: Set<string>, gaps: Set<string>): value is EvaluationReport["analysis"] {
  if (!object(value) || !rate(value.disagreement_threshold) || !strings(value.coverage_gaps) || !Array.isArray(value.retrieval_misses)) return false;
  return value.coverage_gaps.length === gaps.size && new Set(value.coverage_gaps).size === gaps.size
    && value.coverage_gaps.every((id) => gaps.has(id))
    && [value.hybrid_improved, value.hybrid_regressed, value.disagreements].every((ids) => strings(ids) && ids.every((id) => covered.has(id)))
    && value.retrieval_misses.every((miss) => object(miss) && string(miss.query_id) && covered.has(miss.query_id)
      && Array.isArray(miss.methods) && miss.methods.length > 0 && miss.methods.every((method) => retrievalMethods.some((entry) => entry === method)));
}

export function isEvaluationReport(value: unknown): value is EvaluationReport {
  if (!object(value) || value.schema_version !== 1 || !string(value.generated_at) || !Number.isFinite(Date.parse(value.generated_at))
    || !count(value.query_count) || value.query_count < 1 || !count(value.scored_query_count) || !object(value.corpus)
    || !provenance(value.provenance) || !methodMap(value.methods, methodEvaluation) || !Array.isArray(value.queries)
    || value.queries.length !== value.query_count || !value.queries.every(queryEvaluation) || !constraints(value.constraints)) return false;
  const { active_jobs, total_jobs, active_with_embeddings, catalog_sha256 } = value.corpus;
  if (!count(active_jobs) || !count(total_jobs) || !count(active_with_embeddings) || !digest(catalog_sha256)
    || active_with_embeddings > active_jobs || active_jobs > total_jobs) return false;
  const covered = new Set(value.queries.filter((query) => query.coverage_gap === null).map((query) => query.id));
  const gaps = new Set(value.queries.filter((query) => query.coverage_gap !== null).map((query) => query.id));
  const samples = value.query_count * value.provenance.repeats;
  return new Set(value.queries.map((query) => query.id)).size === value.query_count && covered.size === value.scored_query_count
    && Object.values(value.methods).every((method) => method.scored_queries === covered.size && method.latency.samples === samples)
    && analysis(value.analysis, covered, gaps);
}

export function evaluationState(result: BackendResult<EvaluationReport>) {
  if (result.kind === "ok") return { kind: "ready", report: result.data } as const;
  if (result.kind === "unreachable") return { kind: "error", title: "Backend unavailable", message: "Start the local FastAPI server to view the latest benchmark." } as const;
  if (result.kind === "http-error" && result.status === 404) {
    return { kind: "missing", title: "No benchmark report yet", message: "Run the retrieval benchmark from the backend directory to generate the report." } as const;
  }
  return { kind: "error", title: "Benchmark report unavailable", message: "The backend did not provide a valid report. Regenerate the benchmark and try again." } as const;
}
