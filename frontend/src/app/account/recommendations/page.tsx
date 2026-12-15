import Link from "next/link";
import { DashboardShell } from "@/components/dashboard-shell";
import { RecommendationSearch } from "@/components/recommendation-search";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function CandidateRecommendationsPage() {
  const result = await loadCandidateProfile();
  return (
    <DashboardShell page="/account/recommendations" title="Job Recommendations">
      <div className="page-heading discover-heading">
        <div><h1>Job Recommendations</h1><p>Search jobs ranked against your skills and preferred roles. Mandatory requirements filter results first.</p></div>
        <Link className="secondary-link" href="/account/profile" prefetch={false}>View Candidate Profile</Link>
      </div>
      <p className="discover-context">Listings marked <strong>Synthetic</strong> are fictional and are included for demonstration.</p>
      {result.ok ? <RecommendationSearch personal />
        : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
    </DashboardShell>
  );
}
