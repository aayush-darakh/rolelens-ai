import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { AuthAction } from "@/components/auth-actions";
import { DashboardShell } from "@/components/dashboard-shell";
import { ProfileOverview } from "@/components/profile-overview";
import { getWorkspaceAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function AccountPage() {
  if (!authConfig()) notFound();
  const account = await getWorkspaceAccount();
  if (!account) redirect("/sign-in?reason=session");

  if (account.role === "candidate") {
    const result = await loadCandidateProfile();
    if (result.ok && !result.data.onboarded) redirect("/account/onboarding");
    return (
      <DashboardShell page="/account" title="Overview">
        <div className="page-heading">
          <div><h1>Your career workspace</h1><p>Review the skills and preferences that shape your matches.</p></div>
          <Link className="primary-link" href="/account/recommendations" prefetch={false}>Find jobs</Link>
        </div>
        {result.ok ? <>
          <ProfileOverview profile={result.data.profile} />
          <div className="profile-actions profile-editor-actions">
            <Link className="secondary-link" href="/account/profile" prefetch={false}>Edit Candidate Profile</Link>
            <Link className="secondary-link" href="/account/profile#preference-history" prefetch={false}>Preference History</Link>
          </div>
        </> : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
      </DashboardShell>
    );
  }

  return (
    <main className="auth-page">
      <h1>Your account</h1>
      <p>You are signed in. Career tools are available through the guest demo.</p>
      <div className="auth-actions">
        <AuthAction logout />
        <Link href="/">Explore as Guest</Link>
      </div>
    </main>
  );
}
