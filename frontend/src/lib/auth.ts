import "server-only";
import { cache } from "react";
import { headers } from "next/headers";
import NextAuth from "next-auth";
import { getToken } from "next-auth/jwt";
import Google from "next-auth/providers/google";
import { accountDisplay, accountNameClaims } from "@/lib/account-display";
import { allowsAuthRequest, authConfig, verifiedGoogleIdentity } from "@/lib/auth-policy";

type Account = { id: string; role: "candidate" | "admin" };
type AccountSession = { account_id: string; role: Account["role"]; session_id: string; expires_at: string };
type AuthConfig = NonNullable<ReturnType<typeof authConfig>>;
type AccountAction = "register" | "session" | "revoke" | "access/candidate" | "access/admin"
  | "account/details" | "account/details/update"
  | `candidate/${"profile" | "profile/update" | "history" | "recommendations"}`
  | "candidate/account-delete"
  | `candidate/assistant/${"list" | "history" | "chat" | "rename" | "delete"}`
  | `candidate/bookmarks/${"list" | "save" | "remove" | "status"}`
  | `candidate/applications/${"list" | "create" | "edit" | "delete" | "stats"}`
  | `admin/${"overview" | "accounts" | "account-status" | "jobs" | "job-create" | "job-edit" | "job-status" | "job-embed" | "audit"}`;

declare module "next-auth" {
  interface Session {
    account?: Account;
  }
}

const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;

async function accountRequest(config: AuthConfig, action: "register" | "session", body: object): Promise<AccountSession | null> {
  const response = await sendToAccountService(config, action, body);
  if (!response?.ok) return null;
  try {
    const data = await response.json();
    if (typeof data.account_id === "string" && uuid.test(data.account_id)
        && typeof data.session_id === "string" && uuid.test(data.session_id)
        && (data.role === "candidate" || data.role === "admin")
        && typeof data.expires_at === "string" && Date.parse(data.expires_at) > Date.now()) return data;
  } catch {
    return null;
  }
  return null;
}

export async function sendToAccountService(config: AuthConfig, action: AccountAction, body: object, timeout = 8000) {
  try {
    return await fetch(new URL(`/api/auth/internal/${action}`, config.backend), {
      method: "POST", cache: "no-store", redirect: "error", signal: AbortSignal.timeout(timeout),
      headers: { Authorization: `Bearer ${config.serviceToken}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    return null;
  }
}

export function createAuthentication(config: AuthConfig) {
  return NextAuth({
    secret: config.secret,
    trustHost: true,
    useSecureCookies: true,
    session: { strategy: "jwt", maxAge: 8 * 60 * 60 },
    providers: [Google({
      clientId: config.googleId, clientSecret: config.googleSecret,
      checks: ["state", "pkce", "nonce"],
      authorization: { params: { scope: "openid profile email" } },
    })],
    pages: { signIn: "/sign-in", error: "/sign-in" },
    // Auth.js errors can carry provider responses. Emit only fixed log messages.
    logger: { error: () => console.error("Authentication request failed"), warn: () => {}, debug: () => {} },
    callbacks: {
      async jwt({ token, account, profile }) {
        let current: AccountSession | null;
        if (account) {
          const identity = verifiedGoogleIdentity(account, profile);
          if (!identity) return null;
          current = await accountRequest(config, "register", identity);
        } else {
          if (typeof token.sid !== "string" || !uuid.test(token.sid)) return null;
          current = await accountRequest(config, "session", { session_id: token.sid });
          if (current?.session_id !== token.sid) return null;
        }
        if (!current) return null;
        return { sid: current.session_id, accountId: current.account_id, role: current.role, expiresAt: current.expires_at,
          ...accountDisplay(account ? profile : token), ...accountNameClaims(account ? profile : token) };
      },
      session({ token }) {
        if (typeof token.accountId !== "string" || (token.role !== "candidate" && token.role !== "admin")
            || typeof token.expiresAt !== "string") return { expires: new Date(0).toISOString() };
        return { expires: token.expiresAt, account: { id: token.accountId, role: token.role } };
      },
    },
    events: {
      async signOut(message) {
        if ("token" in message && typeof message.token?.sid === "string" && uuid.test(message.token.sid)) {
          const response = await sendToAccountService(config, "revoke", { session_id: message.token.sid });
          if (!response?.ok) console.error("Authentication session revocation failed");
        }
      },
    },
  });
}

export const getCurrentAccount = cache(async () => {
  const config = authConfig();
  if (!config || !allowsAuthRequest(await headers(), config.origin)) return null;
  return (await createAuthentication(config).auth())?.account ?? null;
});

async function readSessionToken(incoming: Pick<Headers, "get">, method: string) {
  const config = authConfig();
  if (!config || !allowsAuthRequest(incoming, config.origin, method)) return null;

  // getToken also accepts a bearer header. Supply only the Auth.js cookie here.
  const token = await getToken({
    req: { headers: new Headers({ cookie: incoming.get("cookie") ?? "" }) },
    secret: config.secret, secureCookie: true,
  });
  if (typeof token?.sid !== "string" || !uuid.test(token.sid)) return null;
  return { config, sessionId: token.sid, token };
}

export async function getSessionReference(incoming: Pick<Headers, "get">, method = "GET") {
  const session = await readSessionToken(incoming, method);
  return session && { config: session.config, sessionId: session.sessionId };
}

export const getToolbarIdentity = cache(async () => {
  const token = (await readSessionToken(await headers(), "GET"))?.token;
  return { ...accountDisplay(token), ...accountNameClaims(token) };
});

export async function getWorkspaceAccount(): Promise<Account | null> {
  const session = await getSessionReference(await headers());
  if (!session) return null;
  const { config, sessionId } = session;
  const body = { session_id: sessionId };
  const current = await accountRequest(config, "session", body);
  if (!current || current.session_id !== sessionId) return null;
  const authorized = await sendToAccountService(config, `access/${current.role}`, body);
  return authorized?.ok ? { id: current.account_id, role: current.role } : null;
}
