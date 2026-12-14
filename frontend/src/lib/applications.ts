export const statuses = ["planned", "applied", "assessment", "interviewing", "offer", "accepted", "rejected", "withdrawn"] as const;
export type Status = typeof statuses[number];

export type Application = {
  id: string;
  job_id: string | null;
  company: string;
  title: string;
  is_synthetic: boolean;
  external_url: string | null;
  status: Status;
  applied_on: string | null;
  deadline: string | null;
  next_event_on: string | null;
  notes: string | null;
};

export async function applicationRequest<T>(action: "list" | "create" | "edit" | "delete" | "stats", fields: object = {}, signal?: AbortSignal): Promise<T> {
  const response = await fetch("/api/candidate/applications", {
    method: "POST", cache: "no-store", signal, headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action, ...fields }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.error === "string" ? body.error : "The tracker is unavailable.");
  return body as T;
}
