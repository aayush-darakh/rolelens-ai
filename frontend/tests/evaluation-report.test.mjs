import assert from "node:assert/strict";
import test from "node:test";
import { evaluationState, isEvaluationReport, retrievalMethods } from "../src/lib/evaluation-report.ts";

const metrics = { precision_at_5: 0.2, recall_at_10: 1, ndcg_at_5: 1, mrr_at_10: 1 };

function sample() {
  const digest = "a".repeat(64);
  const methods = Object.fromEntries(retrievalMethods.map((name) => [name, {
    metrics: { ...metrics }, scored_queries: 1, latency: { samples: 1, p50_ms: 4.5, p95_ms: null },
  }]));
  return {
    schema_version: 1, generated_at: "2026-11-22T08:00:00Z", query_count: 1, scored_query_count: 1,
    corpus: { active_jobs: 1, total_jobs: 1, active_with_embeddings: 1, catalog_sha256: digest },
    provenance: {
      fixture_version: "test", fixture_sha256: digest, label_status: "provisional", label_author: "Codex", human_review_required: true,
      judgment_count: 1, label_methodology: "Test judgment", embedding_model: "Test model", embedding_revision: "revision",
      postgresql_version: "17", pgvector_version: "0.8.7", result_limit: 10, hybrid_candidate_limit: 40, repeats: 1,
      model_initialization_excluded: true, measurement_conditions: "Test setting", aggregation: "Covered queries",
    },
    methods,
    queries: [{ id: "sample", query: "Test query", topic: "Test", coverage_gap: null, known_relevant: 1,
      methods: Object.fromEntries(retrievalMethods.map((name) => [name, { metrics, ranked_ids: ["job"] }])) }],
    analysis: { hybrid_improved: [], hybrid_regressed: [], coverage_gaps: [], disagreements: [], retrieval_misses: [], disagreement_threshold: 0.2 },
    constraints: { executed: 1, passed: 1, failed: 0, returned_jobs: 1, violations: 0, violation_rate: 0,
      cases: [{ id: "case", name: "Test constraint", passed: true, returned_jobs: 1, violations: 0, evidence: "Observed one job." }] },
  };
}

test("accepts a complete report and preserves unavailable latency statistics", () => {
  const report = sample();
  assert.equal(isEvaluationReport(report), true);
  assert.deepEqual(evaluationState({ kind: "ok", data: report }), { kind: "ready", report });
  assert.equal(report.methods.keyword.latency.p95_ms, null);
});

test("rejects invalid values and missing or inconsistent report sections", () => {
  for (const mutate of [
    (data) => { delete data.methods.semantic; },
    (data) => { data.generated_at = "invalid"; },
    (data) => { data.methods.keyword.metrics.ndcg_at_5 = 2; },
    (data) => { data.constraints.violations = 2; },
    (data) => { data.methods.hybrid.latency.samples = 12; },
    (data) => { data.analysis.hybrid_regressed = ["unknown"]; },
    (data) => { data.provenance.human_review_required = false; },
  ]) {
    const report = sample();
    mutate(report);
    assert.equal(isEvaluationReport(report), false);
  }
});

test("missing, malformed and offline reports do not expose a metrics payload", () => {
  const missing = evaluationState({ kind: "http-error", status: 404 });
  const invalid = evaluationState({ kind: "invalid-response" });
  const offline = evaluationState({ kind: "unreachable" });
  assert.equal(missing.title, "No benchmark report yet");
  assert.equal(invalid.title, "Benchmark report unavailable");
  assert.equal(offline.title, "Benchmark unavailable");
  for (const state of [missing, invalid, offline]) assert.equal("report" in state, false);
});
