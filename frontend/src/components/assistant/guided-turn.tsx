import Link from "next/link";
import { ProfileOverview } from "@/components/profile-overview";
import { RecommendationCard, RecommendationEvidence } from "@/components/recommendation-card";
import { searchSummary, type GuidedTurn } from "@/lib/assistant-timeline";
import type { Recommendation } from "@/types/career";

export function GuidedTurnView({ turn, explain, personal = false }: {
  turn: GuidedTurn; explain: (job: Recommendation) => void; personal?: boolean;
}) {
  const { reply } = turn;
  return (
    <li className="guided-turn">
      <div className="guided-user"><span className="guided-speaker">You</span><p>{turn.action}</p></div>
      <article className="guided-response" id={`guided-turn-${turn.id}`} tabIndex={-1}>
        <p className="guided-speaker">RoleLens Search Engine</p>
        {reply.kind === "pending" && <p className="muted-copy" role="status">{reply.message}</p>}
        {reply.kind === "error" && <p className="content-state content-state-error" role="alert">{reply.message}</p>}
        {reply.kind === "search" && <>
          <p className="guided-summary" role="status">{searchSummary(reply.results.total_returned)}</p>
          {reply.results.results.length ? <>
            <p className="muted-copy score-note">Ranking scores order these results. They do not represent hiring probabilities.</p>
            <div className="guided-results">
              {reply.results.results.map((job) => <RecommendationCard key={job.job_id} job={job} personal={personal} onExplain={explain} />)}
            </div>
          </> : <p className="muted-copy">Try a broader query or review your mandatory requirements in Candidate Profile.</p>}
        </>}
        {reply.kind === "profile" && <>
          <p className="guided-summary" role="status">Here is your saved candidate profile.</p>
          <ProfileOverview profile={reply.profile} headingLevel={3} />
          <Link className="secondary-link guided-profile-link" href={personal ? "/account/profile" : "/profile?edit=1"} prefetch={false}>
            {personal ? "View Candidate Profile" : "Edit Candidate Profile"}
          </Link>
        </>}
        {reply.kind === "explanation" && (
          <section className="detail-card guided-evidence">
            <h3>{reply.job.title}</h3>
            <p className="muted-copy">{reply.job.company}</p>
            <RecommendationEvidence job={reply.job} />
          </section>
        )}
      </article>
    </li>
  );
}
