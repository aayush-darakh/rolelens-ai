import assert from "node:assert/strict";
import test from "node:test";
import { allowsPublicRequest } from "../src/lib/demo-access.ts";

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
