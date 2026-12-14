import { DashboardShell } from "@/components/dashboard-shell";
import { ProfileHeading, ProfileWorkspace } from "@/components/profile-workspace";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function CandidateProfilePage() {
  const result = await loadCandidateProfile();
  return (
    <DashboardShell page="/account/profile" title="Candidate Profile">
      {result.ok ? <ProfileWorkspace initialProfile={result.data.profile} personal />
        : <><ProfileHeading /><p className="content-state content-state-error" role="alert">{result.error.message}</p></>}
    </DashboardShell>
  );
}
