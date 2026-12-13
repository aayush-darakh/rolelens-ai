import { Suspense } from "react";
import { DashboardCard } from "@/components/dashboard-card";
import { DashboardShell } from "@/components/dashboard-shell";
import { Icon } from "@/components/icon";
import { SystemStatus } from "@/components/system-status";
import { workspaceAreas } from "@/lib/workspace";
import { checkBackendHealth } from "@/lib/health";
import { publicDemo } from "@/lib/demo-access";

export const dynamic = "force-dynamic";

async function LiveSystemStatus() {
  return <SystemStatus health={await checkBackendHealth()} />;
}

export default function Overview() {
  return (
    <DashboardShell page="/" title="Overview">
          <section aria-labelledby="overview-title" className="hero overflow-hidden">
            <div className="hero-content relative">
              <h1 id="overview-title">Intelligent Career Discovery</h1>
              <p>{publicDemo() ? "Search synthetic job listings and see why they match a fictional candidate profile."
                : "Find relevant roles, shape your candidate profile, and understand what makes a job a good match."}</p>
              <a className="primary-link" href="#workspace">
                <Icon name="overview" />
                Explore workspace
              </a>
            </div>
            <div className="hero-art" aria-hidden="true">
              <div className="orbit orbit-outer" />
              <div className="orbit orbit-middle" />
              <div className="orbit orbit-inner" />
              <div className="orbit-axis" />
              <div className="orbit-point orbit-point-one" />
              <div className="orbit-point orbit-point-two" />
              <div className="orbit-point orbit-point-three" />
              <div className="hero-mark"><span className="lens-mark" /></div>
            </div>
          </section>

          <div className="dashboard-grid grid items-start">
            <section id="workspace" aria-labelledby="workspace-title">
              <h2 id="workspace-title" className="section-title">Workspace areas</h2>
              <div className="feature-grid grid">
                {workspaceAreas.map((area) => <DashboardCard key={area.name} {...area} />)}
              </div>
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
