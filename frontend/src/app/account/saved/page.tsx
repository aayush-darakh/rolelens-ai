import Link from "next/link";
import { DashboardShell } from "@/components/dashboard-shell";
import { SavedJobs } from "@/components/saved-jobs";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function SavedJobsPage() {
  const result = await loadCandidateProfile();
  return <DashboardShell page="/account/saved" title="Saved Jobs">
    <div className="page-heading">
      <div><h1>Saved Jobs</h1><p>Review bookmarked roles and decide which opportunities to track.</p></div>
      <Link href="/account/recommendations" className="secondary-link" prefetch={false}>Browse recommendations</Link>
    </div>
    {result.ok ? <SavedJobs /> : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
  </DashboardShell>;
}
