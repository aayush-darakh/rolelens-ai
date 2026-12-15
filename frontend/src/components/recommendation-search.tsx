"use client";

import { useId, useRef, useState, type CSSProperties, type FormEvent } from "react";
import { ExclusionAudit } from "@/components/exclusion-audit";
import { Icon } from "@/components/icon";
import { RecommendationCard } from "@/components/recommendation-card";
import { requestRecommendations } from "@/lib/career-client";
import { parseSearchInput, searchLimits } from "@/lib/search-input";
import type { SearchResults } from "@/types/career";

function DiscoverResults({ results, personal }: { results: SearchResults; personal: boolean }) {
  const groupId = useId();
  const [selectedId, setSelectedId] = useState<string | undefined>(results.results[0]?.job_id);

  return (
    <div className="discover-result-list" style={{ "--result-count": results.results.length } as CSSProperties}>
      {results.results.map((job, index) => {
        const visible = job.job_id === selectedId;
        const panelId = `${groupId}-job-${index}`;
        return (
          <div className="discover-result" key={job.job_id}>
            <button type="button" className="discover-result-picker" aria-expanded={visible} aria-controls={panelId}
              onClick={() => setSelectedId(visible ? undefined : job.job_id)}>
              <span className="discover-result-identity">
                <strong>{job.title}</strong>
                <span>{job.company}{job.is_synthetic ? " · Synthetic" : ""}</span>
              </span>
              <span className="discover-result-score"><span>Ranking score</span><strong className="technical-value">{job.ranking_score.toFixed(3)}</strong></span>
            </button>
            <div className="discover-result-panel" id={panelId} hidden={!visible}>
              <RecommendationCard job={job} personal={personal} expanded />
            </div>
          </div>
        );
      })}
      {selectedId === undefined && <p className="content-state discover-selection-hint">Select a job to review its match evidence.</p>}
    </div>
  );
}

export function RecommendationSearch({ personal = false }: { personal?: boolean }) {
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(String(searchLimits.default));
  const [audit, setAudit] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [lastSearch, setLastSearch] = useState<{ results: SearchResults; showAudit: boolean } | null>(null);
  const inFlight = useRef(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const parsed = parseSearchInput({ query, limit: limit === "" ? undefined : Number(limit), include_exclusions: audit });
    if ("message" in parsed) {
      setError(parsed.message);
      return;
    }

    inFlight.current = true;
    setError("");
    setPending(true);
    setLastSearch(null);
    try {
      const result = await requestRecommendations(parsed.input, personal);
      if (result.ok) {
        setLastSearch({ results: result.data, showAudit: parsed.input.include_exclusions });
      } else {
        setError(result.error.message);
      }
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  const results = lastSearch?.results;
  return (
    <>
      <form className="detail-card search-form discover-search" noValidate onSubmit={submit}>
        <div className="search-fields">
          <div className="search-query">
            <label htmlFor="search-query">What roles are you looking for?</label>
            <div className="discover-query-field">
              <Icon name="search" />
              <textarea id="search-query" rows={2} value={query} required onChange={(event) => setQuery(event.target.value)}
                placeholder="Find Python backend and AI engineering internships matching my skills." />
            </div>
          </div>
          <div className="search-controls">
            <div className="search-limit">
              <label htmlFor="search-limit">Result limit</label>
              <input id="search-limit" type="number" min={searchLimits.minimum} max={searchLimits.maximum} step={1}
                value={limit} placeholder={String(searchLimits.default)} onChange={(event) => setLimit(event.target.value)} />
            </div>
            <button className="primary-link search-submit" type="submit" disabled={pending}>{pending ? "Searching…" : "Search jobs"}</button>
          </div>
        </div>
        <label className="audit-option">
          <input type="checkbox" checked={audit} onChange={(event) => setAudit(event.target.checked)} />
          Show why some jobs were excluded.
        </label>
      </form>

      {error && <div className="content-state content-state-error search-feedback" role="alert">{error}</div>}
      {pending && <div className="content-state search-feedback" role="status">Searching the catalog using your saved profile…</div>}
      {results && (
        <section aria-labelledby="results-title" className="recommendation-results">
          <div className="results-heading">
            <h2 id="results-title" className="section-title">Recommendations</h2>
            <p className="results-count" role="status">{results.total_returned} {results.total_returned === 1 ? "result" : "results"}</p>
          </div>
          <p className="muted-copy submitted-query">Results for “{results.query}”</p>
          {results.results.length ? (
            <>
              <p className="score-note muted-copy">Ranking scores order results for this request. They do not represent hiring probabilities.</p>
              <DiscoverResults results={results} personal={personal} />
            </>
          ) : <div className="content-state">
            <h3>No recommendations found</h3>
            <p>Try a broader search query or review the mandatory requirements on your candidate profile.</p>
          </div>}
          {lastSearch.showAudit && <ExclusionAudit exclusions={results.exclusions} />}
        </section>
      )}
    </>
  );
}
