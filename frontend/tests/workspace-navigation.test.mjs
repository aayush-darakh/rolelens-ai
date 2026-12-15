import assert from "node:assert/strict";
import test from "node:test";
import { getWorkspaceCurrent, getWorkspaceNavigation } from "../src/lib/workspace.ts";

test("guest navigation preserves public destinations without candidate actions", () => {
  const navigation = getWorkspaceNavigation("/insights");
  assert.equal(navigation.role, "guest");
  assert.deepEqual(navigation.primary.map(({ href }) => href), ["/", "/recommendations", "/assistant"]);
  assert.deepEqual(navigation.more.map(({ href }) => href), ["/profile", "/insights"]);
});

test("candidate navigation keeps the existing profile, saved jobs, and tracker in More", () => {
  for (const page of ["/account", "/account/profile", "/account/onboarding", "/account/privacy"]) {
    const navigation = getWorkspaceNavigation(page);
    assert.equal(navigation.role, "candidate");
    assert.deepEqual(navigation.primary.map(({ href }) => href), ["/account", "/account/recommendations", "/account/assistant"]);
    assert.deepEqual(navigation.more.map(({ href }) => href), ["/account/profile", "/account/saved", "/account/applications"]);
  }
});

test("the administrator shell exposes its single workspace destination", () => {
  const navigation = getWorkspaceNavigation("/admin");
  assert.equal(navigation.role, "admin");
  assert.deepEqual(navigation.primary.map(({ href }) => href), ["/admin"]);
  assert.deepEqual(navigation.more, []);
});

test("only the exact route is the current page, with onboarding indicated under profile", () => {
  assert.equal(getWorkspaceCurrent("/account/saved", "/account/saved"), "page");
  assert.equal(getWorkspaceCurrent("/account/onboarding", "/account/profile"), "location");
  assert.equal(getWorkspaceCurrent("/account/assistant", "/account"), undefined);
  assert.equal(getWorkspaceCurrent("/account/privacy", "/account/profile"), undefined);
});
