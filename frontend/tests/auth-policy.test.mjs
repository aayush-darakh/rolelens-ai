import assert from "node:assert/strict";
import { test } from "node:test";
import { allowsAuthRequest, authConfig, verifiedGoogleIdentity } from "../src/lib/auth-policy.ts";

const local = {
  ROLELENS_AUTH_ENABLED: "1",
  AUTH_URL: "http://localhost:3000",
  BACKEND_BASE_URL: "http://127.0.0.1:8000",
  AUTH_SECRET: "s".repeat(48),
  AUTH_GOOGLE_ID: "example",
  AUTH_GOOGLE_SECRET: "test-fixture",
  ROLELENS_AUTH_SERVICE_TOKEN: "a".repeat(64),
};

test("authentication requires complete configuration and secure hosted transport", () => {
  assert.ok(authConfig(local));
  assert.equal(authConfig({ ...local, AUTH_SECRET: "" }), null);
  assert.equal(authConfig({ ...local, AUTH_URL: "https://demo.example" }), null);
  const hosted = { ...local, AUTH_URL: "https://demo.example", ROLELENS_PUBLIC_DEMO: "1",
    ROLELENS_PUBLIC_ORIGIN: "https://demo.example", BACKEND_BASE_URL: "https://api.example" };
  assert.ok(authConfig(hosted));
  assert.equal(authConfig({ ...hosted, ROLELENS_DEMO_SERVICE_TOKEN: hosted.ROLELENS_AUTH_SERVICE_TOKEN }), null);
  assert.equal(authConfig({ ...hosted, BACKEND_BASE_URL: "http://127.0.0.1:8000" }), null);
});

test("auth writes require the configured host and same origin", () => {
  const origin = "https://demo.example";
  const same = { host: "demo.example", origin };
  assert.equal(allowsAuthRequest(new Headers(same), origin, "POST"), true);
  for (const headers of [
    { host: "demo.example" },
    { ...same, origin: "https://other.example" },
    { ...same, "sec-fetch-site": "cross-site" },
    { ...same, host: "other.example", "x-forwarded-host": "demo.example" },
  ]) assert.equal(allowsAuthRequest(new Headers(headers), origin, "POST"), false);
  const callback = { host: "demo.example", "sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate" };
  assert.equal(allowsAuthRequest(new Headers(callback), origin), true);
  assert.equal(allowsAuthRequest(new Headers({ ...callback, "sec-fetch-mode": "cors" }), origin), false);
});

test("registration identity uses only the verified Google issuer and consistent subject", () => {
  const account = { provider: "google", providerAccountId: "41234" };
  const profile = { iss: "https://accounts.google.com", sub: "41234", email: "person@example.test", role: "admin" };
  assert.deepEqual(verifiedGoogleIdentity(account, profile), { issuer: profile.iss, subject: "41234" });
  assert.equal(verifiedGoogleIdentity(account, { ...profile, sub: "different" }), null);
  assert.equal(verifiedGoogleIdentity(account, { ...profile, iss: "https://other.example" }), null);
  assert.equal(verifiedGoogleIdentity({ ...account, provider: "other" }, profile), null);
});
