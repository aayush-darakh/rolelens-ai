import { Icon } from "@/components/icon";
import { RefreshStatus } from "@/components/refresh-status";
import { StatusIndicator, type StatusTone } from "@/components/status-indicator";
import type { DashboardHealth } from "@/types/health";

const apiStatus = {
  connected: { label: "Connected", tone: "positive" },
  disconnected: { label: "Disconnected", tone: "warning" },
  unexpected: { label: "Check failed", tone: "warning" },
} satisfies Record<DashboardHealth["api"], { label: string; tone: StatusTone }>;

const databaseStatus = {
  healthy: { label: "Healthy", tone: "positive" },
  unhealthy: { label: "Unhealthy", tone: "warning" },
  unknown: { label: "Unknown", tone: "neutral" },
} satisfies Record<DashboardHealth["database"], { label: string; tone: StatusTone }>;

export function SystemStatus({ health }: { health: DashboardHealth }) {
  return (
    <section className="workspace-system" aria-labelledby="system-title">
      <h2 id="system-title" className="section-title">System status</h2>
      <div className="status-card">
        <dl aria-live="polite">
          <div className="status-row">
            <dt><Icon name="api" /><span>Backend API<small>FastAPI</small></span></dt>
            <dd><StatusIndicator {...apiStatus[health.api]} /></dd>
          </div>
          <div className="status-row">
            <dt><Icon name="database" /><span>Database<small>PostgreSQL · pgvector</small></span></dt>
            <dd><StatusIndicator {...databaseStatus[health.database]} /></dd>
          </div>
        </dl>
        <div className="status-actions">
          {health.api === "disconnected" && <p>The service may still be starting. Wait a moment and refresh.</p>}
          {health.api === "unexpected" && <p>The API health check returned an unexpected response.</p>}
          {health.database === "unhealthy" && <p>The database health check failed.</p>}
          {health.api === "connected" && health.database === "unknown" && <p>FastAPI is reachable, but the database health check did not return a status. Try refreshing.</p>}
          <RefreshStatus />
        </div>
      </div>
    </section>
  );
}
