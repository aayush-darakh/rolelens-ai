import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { DashboardShell } from "@/components/dashboard-shell";
import { Icon } from "@/components/icon";
import { OrbitArtwork } from "@/components/orbit-artwork";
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
        <div className="candidate-workspace-columns">
          <div className="candidate-workspace-main">
            <section className="candidate-intro" aria-labelledby="candidate-overview-title">
              <div>
                <h1 id="candidate-overview-title">Your career workspace</h1>
                <p className="muted-copy">Review the skills, preferences and eligibility requirements that shape your matches.</p>
                <Link className="primary-link" href="/account/recommendations" prefetch={false}><Icon name="briefcase" />Find jobs</Link>
              </div>
              <OrbitArtwork />
            </section>
            {result.ok ? <section className="candidate-snapshot" aria-labelledby="snapshot-title">
              <h2 id="snapshot-title" className="section-title">Your profile at a glance</h2>
              <ProfileOverview profile={result.data.profile} headingLevel={3} />
            </section> : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
          </div>
          <aside className="candidate-context" aria-label="Workspace shortcuts">
            <section className="detail-card candidate-shortcuts" aria-labelledby="candidate-shortcuts-title">
              <h2 id="candidate-shortcuts-title" className="section-title">Quick actions</h2>
              <nav aria-labelledby="candidate-shortcuts-title">
                <Link className="button-tertiary" href="/account/assistant" prefetch={false}><Icon name="chat" />Career Assistant</Link>
                <Link className="button-tertiary" href="/account/profile" prefetch={false}><Icon name="person" />Edit candidate profile</Link>
                <Link className="button-tertiary" href="/account/saved" prefetch={false}><Icon name="bookmark" />View saved jobs</Link>
                <Link className="button-tertiary" href="/account/applications" prefetch={false}><Icon name="tracker" />Track applications</Link>
              </nav>
            </section>
            <section className="detail-card candidate-shortcuts" aria-labelledby="candidate-history-title">
              <h2 id="candidate-history-title" className="section-title">Preference history</h2>
              <Link className="button-tertiary" href="/account/profile#preference-history" prefetch={false}><Icon name="chart" />View preference changes</Link>
            </section>
          </aside>
        </div>
      </DashboardShell>
    );
  }

  redirect("/admin");
}
