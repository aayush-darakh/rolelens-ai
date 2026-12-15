import { redirect } from "next/navigation";
import { CandidateOnboarding } from "@/components/candidate-onboarding";
import { DashboardShell } from "@/components/dashboard-shell";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function OnboardingPage() {
  const result = await loadCandidateProfile();
  if (result.ok && result.data.onboarded) redirect("/account");
  return (
    <DashboardShell page="/account/onboarding" title="Profile setup">
      <div className="onboarding-workspace">
        <div className="page-heading onboarding-heading">
          <div><h1>Set up your candidate profile</h1><p>Add any skills or job preferences you already know. You can update them later.</p></div>
        </div>
        {result.ok ? <CandidateOnboarding profile={result.data.profile} />
          : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
      </div>
    </DashboardShell>
  );
}
