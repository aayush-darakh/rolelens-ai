import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { DashboardShell } from "@/components/dashboard-shell";
import { Icon } from "@/components/icon";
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
        <section className="detail-card candidate-intro" aria-labelledby="candidate-overview-title">
          <div>
            <p className="core-label">Candidate workspace</p>
            <h1 id="candidate-overview-title">Your career workspace</h1>
            <p className="muted-copy">Review the skills, preferences and eligibility requirements that shape your matches.</p>
          </div>
          <Link className="primary-link" href="/account/recommendations" prefetch={false}><Icon name="briefcase" />Find jobs</Link>
        </section>
        {result.ok ? <section className="candidate-snapshot" aria-labelledby="snapshot-title">
          <div className="core-section-header">
            <h2 id="snapshot-title" className="section-title">Your profile at a glance</h2>
            <div className="profile-actions">
              <Link className="secondary-link" href="/account/profile" prefetch={false}>Edit Candidate Profile</Link>
              <Link className="button-tertiary" href="/account/profile#preference-history" prefetch={false}>Preference History</Link>
            </div>
          </div>
          <ProfileOverview profile={result.data.profile} headingLevel={3} />
        </section> : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
      </DashboardShell>
    );
  }

  redirect("/admin");
}
