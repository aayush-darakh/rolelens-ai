export const publicDemo = (env = process.env) => env.ROLELENS_PUBLIC_DEMO === "1";
export const guestProfileReadOnly = (env = process.env) => publicDemo(env) || env.ROLELENS_AUTH_ENABLED === "1";

export function allowsPublicRequest(headers: Pick<Headers, "get">, method = "GET") {
  const configured = process.env.ROLELENS_PUBLIC_ORIGIN;
  if (!configured || !/^https:\/\/[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$/.test(configured)) return false;
  if (headers.get("host")?.toLowerCase() !== configured.slice(8)) return false;
  const origin = headers.get("origin");
  if (origin !== null && origin !== configured) return false;
  const crossSite = headers.get("sec-fetch-site") === "cross-site";
  if (method === "POST") return !crossSite && origin === configured;
  if (method !== "GET" && method !== "HEAD") return false;
  return !crossSite || (origin === null && headers.get("sec-fetch-mode") === "navigate"
    && headers.get("sec-fetch-dest") === "document");
}
