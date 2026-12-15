import { TagList } from "@/components/tag-list";
import { BookmarkButton } from "@/components/bookmark-button";
import { TrackApplicationButton } from "@/components/track-application-button";
import { displayCategory } from "@/lib/display";
import type { RankingComponents, Recommendation } from "@/types/career";

const scoreLabels = {
  normalized_rrf: "Normalized retrieval fusion",
  required_skill_coverage: "Required skill coverage",
  preferred_skill_coverage: "Preferred skill coverage",
  preferred_role_relevance: "Preferred role relevance",
} satisfies Record<keyof RankingComponents, string>;

function RequiredSkills({ job }: { job: Recommendation }) {
  const evidence = job.explanation;
  return (
      <div className="skill-evidence">
        <section className="matched-skills">
          <h4>Matched required skills</h4>
          <TagList items={evidence?.matched_required_skills} tone="green"
            empty={evidence?.matched_required_skills ? "No required skills matched." : "Skill evidence unavailable."} />
        </section>
        <section className="missing-skills">
          <h4>Required skills not listed in your profile</h4>
          <TagList items={evidence?.required_skills_not_listed}
            empty={evidence?.required_skills_not_listed ? "None reported." : "Skill evidence unavailable."} />
        </section>
      </div>
  );
}

export function RecommendationEvidence({ job, includeRequired = true }: { job: Recommendation; includeRequired?: boolean }) {
  const evidence = job.explanation;
  const role = evidence?.preferred_role_alignment;
  const components = (Object.keys(scoreLabels) as (keyof RankingComponents)[]).flatMap((key) => {
    const score = job.score_breakdown?.[key];
    return typeof score === "number" ? [{ label: scoreLabels[key], score }] : [];
  });

  return <>
        {includeRequired && <RequiredSkills job={job} />}
        <div className="explanation-body">
          <section>
            <h4>Matched preferred skills</h4>
            <TagList items={evidence?.matched_preferred_skills} tone="green"
              empty={evidence?.matched_preferred_skills ? "No preferred skills matched." : "Skill evidence unavailable."} />
          </section>
          <section>
            <h4>Role relevance</h4>
            {role ? <>
              <p>{role.preferred_role ?? "No preferred-role match was reported."}</p>
              {!!role.matched_title_terms?.length && <p className="muted-copy">Matched title terms {role.matched_title_terms.join(", ")}</p>}
              {role.score !== undefined && <p className="muted-copy">Role alignment score <span className="technical-value">{role.score.toFixed(3)}</span></p>}
            </> : <p className="muted-copy">Role evidence unavailable.</p>}
          </section>
          <section>
            <h4>Satisfied mandatory constraints</h4>
            {evidence?.satisfied_hard_constraints?.length ? (
              <ul className="evidence-list">
                {evidence.satisfied_hard_constraints.map(({ constraint, message }) => <li key={constraint}>{message}</li>)}
              </ul>
            ) : <p className="muted-copy">No constraint evidence returned.</p>}
          </section>
          <section>
            <h4>Score breakdown</h4>
            {components.length ? <dl className="score-components">
              {components.map(({ label, score }) => <div key={label}><dt>{label}</dt><dd>{score.toFixed(3)}</dd></div>)}
            </dl> : <p className="muted-copy">No score components returned.</p>}
          </section>
          <section>
            <h4>Recommendation reasons</h4>
            {evidence?.reasons?.length ? (
              <ul className="evidence-list">{evidence.reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul>
            ) : <p className="muted-copy">No recommendation reasons returned.</p>}
          </section>
        </div>
  </>;
}

export function RecommendationCard({ job, onExplain, personal = false, expanded = false }: {
  job: Recommendation; onExplain?: (job: Recommendation) => void; personal?: boolean; expanded?: boolean;
}) {
  const metadata = [job.is_synthetic && "Synthetic", job.location, job.work_mode && displayCategory(job.work_mode),
    job.employment_type && displayCategory(job.employment_type)].filter(Boolean);
  return (
    <article className={`detail-card recommendation-card${expanded ? " recommendation-detail" : ""}`}>
      <div className="recommendation-heading">
        <div>
          {expanded && <p className="core-label">Rank <span className="technical-value">{job.rank}</span></p>}
          <h3>{job.title}</h3><p>{job.company}</p>
        </div>
        <span className="ranking-score"><span>Ranking score</span><strong>{job.ranking_score.toFixed(3)}</strong></span>
      </div>
      {metadata.length > 0 && <p className="job-metadata">{metadata.join(" · ")}</p>}
      {personal && <div className="recommendation-actions">
        <BookmarkButton key={job.job_id} jobId={job.job_id} title={job.title} />
        <TrackApplicationButton key={job.job_id + "-tracker"} jobId={job.job_id} title={job.title} />
      </div>}
      {expanded ? <div className="recommendation-evidence">
        <h4>Match evidence</h4>
        <RecommendationEvidence job={job} />
      </div> : <>
        {job.explanation?.reasons?.[0] && <p className="job-reason">{job.explanation.reasons[0]}</p>}
        <RequiredSkills job={job} />
      </>}
      {onExplain ? (
        <button type="button" className="secondary-link assistant-explain" data-explain-action
          aria-label={`Explain ${job.title} at ${job.company}`} onClick={() => onExplain(job)}>Explain this match</button>
      ) : !expanded && (
        <details className="evidence-details">
          <summary>View match explanation</summary>
          <RecommendationEvidence job={job} includeRequired={false} />
        </details>
      )}
    </article>
  );
}
