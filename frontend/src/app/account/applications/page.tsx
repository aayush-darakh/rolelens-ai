import { ApplicationTracker } from "@/components/application-tracker";
import { DashboardShell } from "@/components/dashboard-shell";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function ApplicationsPage() {
  const result = await loadCandidateProfile();
  return <DashboardShell page="/account/applications" title="Application Tracker">
    <div className="page-heading"><div><h1>Application Tracker</h1><p>Record opportunities, deadlines, and progress. Tracking never submits an application.</p></div></div>
    {result.ok ? <ApplicationTracker />
      : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
  </DashboardShell>;
}
