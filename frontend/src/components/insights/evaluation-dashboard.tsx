import { metricNames, retrievalMethods, type EvaluationReport } from "@/lib/evaluation-report";

const methodLabels = { keyword: "Keyword", semantic: "Semantic", hybrid: "Hybrid RRF" };
const metricLabels = { precision_at_5: "Precision@5", recall_at_10: "Recall@10", ndcg_at_5: "nDCG@5", mrr_at_10: "MRR@10" };
const metricDefinitions = {
  precision_at_5: "The share of the first five positions filled by relevant jobs.",
  recall_at_10: "The share of all known relevant jobs retrieved in the first ten results.",
  ndcg_at_5: "Graded relevance in the first five results, weighted toward the top and normalized against ideal ordering.",
  mrr_at_10: "Mean reciprocal rank of the first relevant result, with zero when none appears in the first ten.",
};
const date = new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" });

function score(value: number | null) { return value === null ? "Unavailable" : value.toFixed(3); }
function milliseconds(value: number | null) { return value === null ? "Unavailable" : `${value.toFixed(2)} ms`; }
function percentage(value: number | null) { return value === null ? "Unavailable" : `${(value * 100).toFixed(1)}%`; }

function RetrievalComparison({ report }: { report: EvaluationReport }) {
  return (
    <section aria-labelledby="retrieval-title" className="insights-section">
      <h2 id="retrieval-title" className="section-title">Retrieval comparison</h2>
      <div className="insights-comparison">
        <div className="detail-card insights-metrics">
          <h3>Quality and latency</h3>
          <p className="muted-copy">Quality averages use the {report.scored_query_count} queries with known relevant jobs.</p>
          <div className="insights-table-scroll" role="region" aria-label="Retrieval benchmark metrics" tabIndex={0}>
            <table className="insights-table">
              <thead><tr><th scope="col">Method</th>{metricNames.map((metric) => <th key={metric} scope="col">{metricLabels[metric]}</th>)}
                <th scope="col">p50</th><th scope="col">p95</th><th scope="col">Samples</th></tr></thead>
              <tbody>{retrievalMethods.map((method) => {
                const evaluation = report.methods[method];
                return <tr key={method}><th scope="row">{methodLabels[method]}</th>
                  {metricNames.map((metric) => <td key={metric}>{score(evaluation.metrics[metric])}</td>)}
                  <td>{milliseconds(evaluation.latency.p50_ms)}</td><td>{milliseconds(evaluation.latency.p95_ms)}</td><td>{evaluation.latency.samples}</td></tr>;
              })}</tbody>
            </table>
          </div>
          <p className="muted-copy insights-caption">Scroll the table to view all metrics and latency samples. Timings are in-process with the local embedding model warmed.</p>
          <details className="evidence-details">
            <summary>Metric definitions</summary>
            <dl className="insights-definitions">
              {metricNames.map((metric) => <div key={metric}><dt>{metricLabels[metric]}</dt><dd>{metricDefinitions[metric]}</dd></div>)}
            </dl>
          </details>
        </div>
        <figure className="detail-card insights-chart">
          <figcaption><h3>Ranking quality</h3><p className="muted-copy">Mean nDCG@5, on a 0–1 scale.</p></figcaption>
          <ul>{retrievalMethods.map((method) => {
            const value = report.methods[method].metrics.ndcg_at_5;
            return <li key={method}><div><span>{methodLabels[method]}</span><strong>{score(value)}</strong></div>
              <span aria-hidden="true" className="insights-bar-track">
                {value !== null && <span className={`insights-bar bar-${method}`} style={{ width: `${value * 100}%` }} />}
              </span></li>;
          })}</ul>
          <div className="insights-axis" aria-hidden="true"><span>0</span><span>0.25</span><span>0.50</span><span>0.75</span><span>1</span></div>
        </figure>
      </div>
    </section>
  );
}

function FailureAnalysis({ report }: { report: EvaluationReport }) {
  const lookup = new Map(report.queries.map((query) => [query.id, query]));
  const { analysis } = report;
  const rankedExamples = [
    { title: "Hybrid ranked higher", empty: "No query had hybrid nDCG above both baselines.", ids: analysis.hybrid_improved },
    { title: "Hybrid ranked lower", empty: "No query had hybrid nDCG below a baseline.", ids: analysis.hybrid_regressed },
  ];
  const scores = (id: string) => retrievalMethods.map((method) => `${methodLabels[method]} ${score(lookup.get(id)!.methods[method].metrics.ndcg_at_5)}`).join(" · ");
  return (
    <section className="insights-section" aria-labelledby="failure-title">
      <h2 id="failure-title" className="section-title">Failure analysis</h2>
      <p className="muted-copy insights-section-description">
        {analysis.disagreements.length} queries had a best-to-worst nDCG@5 spread of at least {analysis.disagreement_threshold.toFixed(2)}.
        {analysis.disagreements[0] && <> Largest spread on “{lookup.get(analysis.disagreements[0])!.query}”. {scores(analysis.disagreements[0])}.</>}
      </p>
      <div className="insights-examples">
        {rankedExamples.map(({ title, ids, empty }) => <article className="detail-card" key={title}>
          <h3>{title}</h3>
          {ids.length ? <ul className="insights-example-list">{ids.slice(0, 2).map((id) => <li key={id}>
            <p>{lookup.get(id)!.query}</p><p className="muted-copy">{scores(id)}</p>
          </li>)}</ul> : <p className="muted-copy">{empty}</p>}
        </article>)}
        <article className="detail-card">
          <h3>Retrieval misses</h3>
          {analysis.retrieval_misses.length ? <ul className="insights-example-list">{analysis.retrieval_misses.slice(0, 3).map((miss) => {
            const query = lookup.get(miss.query_id)!;
            return <li key={miss.query_id}><p>{query.query}</p><p className="muted-copy">
              {miss.methods.map((method) => methodLabels[method]).join(", ")} found none of {query.known_relevant} known relevant jobs in the top ten.
            </p></li>;
          })}</ul> : <p className="muted-copy">Every method retrieved at least one known relevant job in the top ten for each scored query.</p>}
        </article>
        <article className="detail-card">
          <h3>Corpus coverage gaps</h3>
          {analysis.coverage_gaps.length ? <ul className="insights-example-list">{analysis.coverage_gaps.map((id) => <li key={id}>
            <p>{lookup.get(id)!.query}</p><p className="muted-copy">{lookup.get(id)!.coverage_gap}</p>
          </li>)}</ul> : <p className="muted-copy">Every query had at least one known relevant listing.</p>}
        </article>
      </div>
    </section>
  );
}

function ConstraintReliability({ constraints }: { constraints: EvaluationReport["constraints"] }) {
  return <section className="insights-section" aria-labelledby="constraint-title">
    <h2 id="constraint-title" className="section-title">Constraint reliability</h2>
    <div className="detail-card">
      <dl className="constraint-summary">
        <div><dt>Passed</dt><dd>{constraints.passed} of {constraints.executed}</dd></div>
        <div><dt>Failed</dt><dd>{constraints.failed}</dd></div>
        <div><dt>Violations</dt><dd>{constraints.violations} of {constraints.returned_jobs} returned</dd></div>
        <div><dt>Violation rate</dt><dd>{percentage(constraints.violation_rate)}</dd></div>
      </dl>
      <ul className="constraint-cases">{constraints.cases.map((item) => <li key={item.id}>
        <div><h3>{item.name}</h3><p className="muted-copy">{item.evidence}</p></div>
        <span className={`case-status ${item.passed ? "case-passed" : "case-failed"}`}>{item.passed ? "Passed" : "Failed"}</span>
      </li>)}</ul>
    </div>
  </section>;
}

export function EvaluationDashboard({ report }: { report: EvaluationReport }) {
  const p = report.provenance;
  return <div className="insights-dashboard">
    <p className="demo-notice"><strong>Provisional relevance labels.</strong> Codex judged this synthetic catalog. Independent human review is required.</p>
    <dl className="detail-card insights-overview" aria-label="Benchmark overview">
      <div><dt>Evaluated queries</dt><dd>{report.query_count}<p>{report.scored_query_count} scored · {report.analysis.coverage_gaps.length} coverage gaps</p></dd></div>
      <div><dt>Active jobs</dt><dd>{report.corpus.active_jobs}<p>{report.corpus.total_jobs} total synthetic listings</p></dd></div>
      <div><dt>Constraint pass rate</dt><dd>{percentage(report.constraints.executed ? report.constraints.passed / report.constraints.executed : null)}<p>{report.constraints.passed} of {report.constraints.executed} scenarios passed</p></dd></div>
      <div className="insights-date"><dt>Report generated</dt><dd><time dateTime={report.generated_at}>{date.format(new Date(report.generated_at))} IST</time></dd></div>
    </dl>
    <RetrievalComparison report={report} />
    <FailureAnalysis report={report} />
    <ConstraintReliability constraints={report.constraints} />
    <section className="insights-section" aria-labelledby="methodology-title">
      <h2 id="methodology-title" className="section-title">Methodology and limitations</h2>
      <div className="detail-card insights-methodology">
        <p>{p.label_methodology}</p>
        <p>{p.aggregation}</p>
        <p>{p.measurement_conditions}</p>
        <p>The synthetic corpus and small evaluation set support local comparisons. The scores provide no real-world hiring guarantees or evidence of statistical significance. Live LLM quality has not been evaluated.</p>
        <details className="evidence-details">
          <summary>Benchmark provenance</summary>
          <dl className="insights-provenance">
            <div><dt>Fixture</dt><dd>{p.fixture_version} · {p.judgment_count} judgments</dd></div>
            <div><dt>Fixture SHA-256</dt><dd><code>{p.fixture_sha256}</code></dd></div>
            <div><dt>Catalog SHA-256</dt><dd><code>{report.corpus.catalog_sha256}</code></dd></div>
            <div><dt>Model</dt><dd>{p.embedding_model} · <code>{p.embedding_revision}</code></dd></div>
            <div><dt>Database</dt><dd>PostgreSQL {p.postgresql_version} · pgvector {p.pgvector_version}</dd></div>
            <div><dt>Configuration</dt><dd>{p.result_limit} results · {p.hybrid_candidate_limit} candidates per hybrid channel · {p.repeats} repeats</dd></div>
          </dl>
        </details>
      </div>
    </section>
  </div>;
}
