import Link from "next/link";
import { Suspense } from "react";
import { DashboardShell } from "@/components/dashboard-shell";
import { Icon } from "@/components/icon";
import { OrbitArtwork } from "@/components/orbit-artwork";
import { SystemStatus } from "@/components/system-status";
import { checkBackendHealth } from "@/lib/health";
import { workspaceAreas } from "@/lib/workspace";

export const dynamic = "force-dynamic";

async function LiveSystemStatus() {
  return <SystemStatus health={await checkBackendHealth()} />;
}

export default function Overview() {
  return (
    <DashboardShell page="/" title="Overview">
      <section className="career-intro detail-card" aria-labelledby="overview-title">
        <div className="career-intro-copy">
          <p className="core-label">RoleLens AI · Career discovery</p>
          <h1 id="overview-title">Find your next direction.</h1>
          <p className="intro-lead">Explore roles through the lens of your skills. See what shaped each recommendation and where your experience fits.</p>
          <div className="profile-actions intro-actions">
            <Link className="primary-link" href="/recommendations" prefetch={false}><Icon name="briefcase" />Explore jobs</Link>
            <Link className="secondary-link" href="/assistant" prefetch={false}>Career Assistant</Link>
          </div>
          <p className="intro-demo"><strong>Synthetic demo</strong> · Explore a fictional candidate profile and sample listings.</p>
        </div>
        <OrbitArtwork />
      </section>

      <div className="overview-sections">
        <section id="workspace" aria-labelledby="workspace-title">
          <h2 id="workspace-title" className="section-title">Explore the workspace</h2>
          <ul className="detail-card workspace-directory">
            {workspaceAreas.map(({ name, href, icon, description }) => (
              <li key={href}>
                <Link href={href} prefetch={false}>
                  <span className="directory-icon"><Icon name={icon} /></span>
                  <span><strong>{name}</strong><span className="directory-description">{description}</span></span>
                  <span className="directory-arrow" aria-hidden="true" />
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <Suspense fallback={<section aria-labelledby="system-title">
          <h2 id="system-title" className="section-title">System status</h2>
          <p className="content-state" role="status">Checking FastAPI and PostgreSQL health…</p>
        </section>}>
          <LiveSystemStatus />
        </Suspense>
      </div>
    </DashboardShell>
  );
}
