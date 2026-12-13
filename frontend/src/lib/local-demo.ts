import "server-only";
import { allowsPublicRequest, publicDemo } from "@/lib/demo-access";

export function isLocalRequest(headers: Pick<Headers, "get">): boolean {
  const host = headers.get("host")?.toLowerCase();
  if (!host || !/^(localhost|127\.0\.0\.1|\[::1\])(?::\d{1,5})?$/.test(host)) return false;
  const origin = headers.get("origin");
  if (headers.get("sec-fetch-site") === "cross-site" || origin === "null") return false;
  if (!origin) return true;

  try {
    const url = new URL(origin);
    return url.host === host && (url.protocol === "http:" || url.protocol === "https:");
  } catch {
    return false;
  }
}

export function configuredDemoProfileId(): string | undefined {
  const id = process.env.ROLELENS_DEMO_PROFILE_ID?.trim().toLowerCase();
  return id && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(id) ? id : undefined;
}

export function canReadDemo(headers: Pick<Headers, "get">, method = "GET"): boolean {
  return publicDemo() ? allowsPublicRequest(headers, method) : isLocalRequest(headers);
}
