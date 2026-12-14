export const adminActions = [
  "overview", "accounts", "account-status", "jobs", "job-create", "job-edit", "job-status", "job-embed", "audit",
] as const;
export type AdminAction = typeof adminActions[number];

export async function adminRequest<T>(action: AdminAction, input: object = {}, signal?: AbortSignal): Promise<T> {
  const response = await fetch("/api/admin", {
    method: "POST", cache: "no-store", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, ...input }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.error === "string" ? body.error : "The administrator workspace is unavailable.");
  return body as T;
}
