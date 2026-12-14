type Action = "save" | "remove" | "status" | "list";

export async function bookmarkRequest<T>(action: Action, data: object = {}, signal?: AbortSignal): Promise<T> {
  const response = await fetch("/api/candidate/bookmarks", {
    method: "POST", headers: { "Content-Type": "application/json" }, cache: "no-store", signal,
    body: JSON.stringify({ action, ...data }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.error === "string" ? body.error : "Could not load saved jobs.");
  return body as T;
}

export const bookmarkChanged = "rolelens-bookmark-changed";
type PendingCheck = (saved: boolean | null) => void;
const pending = new Map<string, PendingCheck[]>();

export function checkBookmark(jobId: string): Promise<boolean | null> {
  return new Promise((resolve) => {
    if (!pending.size) queueMicrotask(() => {
      const batch = Array.from(pending);
      pending.clear();
      for (let index = 0; index < batch.length; index += 50) {
        const group = batch.slice(index, index + 50);
        void bookmarkRequest<{ saved_ids: string[] }>("status", { job_ids: group.map(([id]) => id) })
          .then(({ saved_ids }) => {
            const saved = new Set(saved_ids);
            group.forEach(([id, checks]) => checks.forEach((check) => check(saved.has(id))));
          })
          .catch(() => group.forEach(([, checks]) => checks.forEach((check) => check(null))));
      }
    });
    pending.set(jobId, [...(pending.get(jobId) ?? []), resolve]);
  });
}
