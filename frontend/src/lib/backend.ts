import "server-only";
import { publicDemo } from "@/lib/demo-access";

export type BackendResult<T> =
  | { kind: "ok"; data: T }
  | { kind: "http-error"; status: number }
  | { kind: "invalid-response" }
  | { kind: "unreachable" };

export async function getBackendJson<T>(
  path: `/${string}`,
  isExpected: (value: unknown) => value is T,
  options: { json?: object; method?: "PATCH"; timeoutMs?: number; readAgentError?: boolean } = {},
): Promise<BackendResult<T>> {
  let response: Response;
  try {
    const baseUrl = new URL(process.env.BACKEND_BASE_URL ?? "http://127.0.0.1:8000");
    if (!["http:", "https:"].includes(baseUrl.protocol) || baseUrl.username || baseUrl.password) {
      return { kind: "unreachable" };
    }
    const endpoint = new URL(path, baseUrl);
    if (endpoint.origin !== baseUrl.origin) return { kind: "unreachable" };
    const headers = new Headers({ Accept: "application/json" });
    if (options.json) headers.set("Content-Type", "application/json");
    if (publicDemo()) {
      const token = process.env.ROLELENS_DEMO_SERVICE_TOKEN;
      if (!token || token.length < 32 || (endpoint.protocol !== "https:" && !["127.0.0.1", "localhost"].includes(endpoint.hostname))) {
        return { kind: "unreachable" };
      }
      headers.set("x-rolelens-demo-token", token);
    }

    response = await fetch(endpoint, {
      cache: "no-store",
      method: options.method ?? (options.json ? "POST" : "GET"),
      headers,
      body: options.json ? JSON.stringify(options.json) : undefined,
      redirect: "manual",
      signal: AbortSignal.timeout(options.timeoutMs ?? 2500),
    });
  } catch {
    return { kind: "unreachable" };
  }

  if (!response.ok && !options.readAgentError) return { kind: "http-error", status: response.status };
  try {
    const data: unknown = await response.json();
    if (isExpected(data)) return { kind: "ok", data };
    return response.ok ? { kind: "invalid-response" } : { kind: "http-error", status: response.status };
  } catch {
    return response.ok ? { kind: "invalid-response" } : { kind: "http-error", status: response.status };
  }
}
