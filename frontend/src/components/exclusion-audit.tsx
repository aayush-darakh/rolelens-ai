import type { ExcludedJob } from "@/types/career";

export function ExclusionAudit({ exclusions }: { exclusions: ExcludedJob[] }) {
  return (
    <details className="detail-card exclusion-audit">
      <summary>Exclusion examples <span className="muted-copy">({exclusions.length} returned)</span></summary>
      <div className="exclusion-content">
        <p className="muted-copy">FastAPI returns up to five examples from the catalog that failed mandatory constraints.</p>
        {exclusions.length ? (
          <ul className="excluded-jobs">
            {exclusions.map((job) => (
              <li key={job.job_id}>
                <h3>{job.title}</h3>
                {job.reasons.length ? (
                  <ul className="evidence-list">
                    {job.reasons.map(({ code, message }) => <li key={code}>{message} <code>{code}</code></li>)}
                  </ul>
                ) : <p className="muted-copy">No reason returned.</p>}
              </li>
            ))}
          </ul>
        ) : <p className="muted-copy">No exclusion examples were returned for this search.</p>}
      </div>
    </details>
  );
}
