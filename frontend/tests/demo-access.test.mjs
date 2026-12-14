import assert from "node:assert/strict";
import test from "node:test";
import { allowsPublicRequest, guestProfileReadOnly } from "../src/lib/demo-access.ts";

test("guest profile is read-only with public demo or v2 authentication enabled", () => {
  assert(!guestProfileReadOnly({}));
  assert(guestProfileReadOnly({ ROLELENS_AUTH_ENABLED: "1" }));
  assert(guestProfileReadOnly({ ROLELENS_PUBLIC_DEMO: "1" }));
});

test("canonical public ingress allows navigation and exact-origin POST only", () => {
  process.env.ROLELENS_PUBLIC_ORIGIN = "https://demo.example.test";
  const host = "demo.example.test";
  const origin = `https://${host}`;
  assert(allowsPublicRequest(new Headers({ host })));
  assert(allowsPublicRequest(new Headers({ host, origin }), "POST"));
  assert(!allowsPublicRequest(new Headers({ host }), "POST"));
  assert(!allowsPublicRequest(new Headers({ host, origin }), "PATCH"));
  assert(!allowsPublicRequest(new Headers({ host: "wrong.test", "x-forwarded-host": host, origin }), "POST"));
  assert(!allowsPublicRequest(new Headers({ host, origin: "https://other.test" })));
  assert(!allowsPublicRequest(new Headers({ host, "sec-fetch-site": "cross-site" })));
  assert(allowsPublicRequest(new Headers({ host, "sec-fetch-site": "cross-site", "sec-fetch-mode": "navigate", "sec-fetch-dest": "document" })));
});
