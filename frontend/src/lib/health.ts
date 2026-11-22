import { getBackendJson } from "@/lib/backend";
import type { BackendApiHealth, BackendDatabaseHealth, DashboardHealth } from "@/types/health";

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isApiHealth(value: unknown): value is BackendApiHealth {
  return isObject(value) && value.status === "healthy" && value.service === "rolelens-backend";
}

function isDatabaseHealth(value: unknown): value is BackendDatabaseHealth {
  return isObject(value) && value.status === "healthy" && value.database === "reachable" && value.pgvector === "enabled";
}

export async function checkBackendHealth(): Promise<DashboardHealth> {
  const [api, database] = await Promise.all([
    getBackendJson("/api/health", isApiHealth),
    getBackendJson("/api/health/db", isDatabaseHealth),
  ]);

  return {
    api: api.kind === "ok" ? "connected" : api.kind === "unreachable" ? "disconnected" : "unexpected",
    database: database.kind === "ok"
      ? "healthy"
      : database.kind === "http-error" && database.status === 503 ? "unhealthy" : "unknown",
  };
}
