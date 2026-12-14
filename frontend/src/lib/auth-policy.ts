export const AUTH_WRITES = ["/api/auth/signin/google", "/api/auth/signout"];

export function authConfig(env: NodeJS.ProcessEnv = process.env) {
  const { AUTH_URL: origin, AUTH_SECRET: secret, AUTH_GOOGLE_ID: googleId,
    AUTH_GOOGLE_SECRET: googleSecret, ROLELENS_AUTH_SERVICE_TOKEN: serviceToken,
    BACKEND_BASE_URL: backend } = env;
  if (env.ROLELENS_AUTH_ENABLED !== "1" || !origin || !secret || secret.length < 32 || !googleId
      || !googleSecret || !serviceToken || !/^[a-f0-9]{64}$/.test(serviceToken) || secret === serviceToken
      || serviceToken === env.ROLELENS_DEMO_SERVICE_TOKEN?.trim() || !backend) {
    return null;
  }
  try {
    const site = new URL(origin);
    const api = new URL(backend);
    const localSite = site.hostname === "localhost";
    if (site.origin !== origin || (!localSite && (env.ROLELENS_PUBLIC_DEMO !== "1" || env.ROLELENS_PUBLIC_ORIGIN !== origin))) return null;
    if (site.protocol !== "https:" && !(localSite && site.protocol === "http:")) return null;
    if (api.username || api.password || api.origin !== backend) return null;
    if (api.protocol !== "https:" && !(localSite && api.protocol === "http:"
      && ["127.0.0.1", "localhost"].includes(api.hostname))) return null;
    return { origin, secret, googleId, googleSecret, serviceToken, backend };
  } catch {
    return null;
  }
}

export function allowsAuthRequest(headers: Pick<Headers, "get">, origin: string, method = "GET") {
  if (headers.get("host")?.toLowerCase() !== new URL(origin).host) return false;
  const requestOrigin = headers.get("origin");
  const crossSite = headers.get("sec-fetch-site") === "cross-site";
  if (method === "POST") return requestOrigin === origin && !crossSite;
  return method === "GET" && (requestOrigin === null || requestOrigin === origin)
    && (!crossSite || (requestOrigin === null && headers.get("sec-fetch-mode") === "navigate"));
}

export function verifiedGoogleIdentity(account: { provider: string; providerAccountId: string } | null | undefined,
                                       profile: { iss?: unknown; sub?: unknown } | undefined) {
  if (account?.provider !== "google" || profile?.iss !== "https://accounts.google.com"
      || typeof profile.sub !== "string" || !/^[!-~]{1,255}$/.test(profile.sub)
      || account.providerAccountId !== profile.sub) return null;
  return { issuer: profile.iss, subject: profile.sub };
}
