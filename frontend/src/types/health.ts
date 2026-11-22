export type BackendApiHealth = { status: "healthy"; service: "rolelens-backend" };

export type BackendDatabaseHealth = {
  status: "healthy";
  database: "reachable";
  pgvector: "enabled";
};

export type DashboardHealth = {
  api: "connected" | "disconnected" | "unexpected";
  database: "healthy" | "unhealthy" | "unknown";
};
