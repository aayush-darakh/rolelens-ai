import "server-only";

export type BackendResult<T> =
  | { kind: "ok"; data: T }
  | { kind: "http-error"; status: number }
  | { kind: "invalid-response" }
  | { kind: "unreachable" };

export async function getBackendJson<T>(
  path: `/${string}`,
  isExpected: (value: unknown) => value is T,
  options: { json?: object; method?: "PATCH"; timeoutMs?: number } = {},
): Promise<BackendResult<T>> {
  let response: Response;
  try {
    const baseUrl = new URL(process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000");
    if (!["http:", "https:"].includes(baseUrl.protocol) || baseUrl.username || baseUrl.password) {
      return { kind: "unreachable" };
    }
    const endpoint = new URL(path, baseUrl);
    if (endpoint.origin !== baseUrl.origin) return { kind: "unreachable" };

    response = await fetch(endpoint, {
      cache: "no-store",
      method: options.method ?? (options.json ? "POST" : "GET"),
      headers: options.json
        ? { Accept: "application/json", "Content-Type": "application/json" }
        : { Accept: "application/json" },
      body: options.json ? JSON.stringify(options.json) : undefined,
      redirect: "manual",
      signal: AbortSignal.timeout(options.timeoutMs ?? 2500),
    });
  } catch {
    return { kind: "unreachable" };
  }

  if (!response.ok) return { kind: "http-error", status: response.status };
  try {
    const data: unknown = await response.json();
    return isExpected(data) ? { kind: "ok", data } : { kind: "invalid-response" };
  } catch {
    return { kind: "invalid-response" };
  }
}
