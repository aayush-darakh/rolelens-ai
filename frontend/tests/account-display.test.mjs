import assert from "node:assert/strict";
import test from "node:test";
import { accountDisplay, accountInitials } from "../src/lib/account-display.ts";

test("toolbar identity retains only available display claims", () => {
  const picture = "https://lh3.googleusercontent.com/a/sample";
  assert.deepEqual(accountDisplay({ name: " Devika Rao ", email: "devika@example.test", picture }), {
    name: "Devika Rao", email: "devika@example.test", picture,
  });
  assert.deepEqual(accountDisplay(undefined), { name: undefined, email: undefined, picture: undefined });
  assert.equal(accountInitials("Devika Rao"), "DR");
});

test("toolbar identity rejects malformed fields and untrusted photo hosts", () => {
  assert.deepEqual(accountDisplay({ name: "a\nb", email: "invalid", picture: "https://lh3.googleusercontent.com.example.test/a" }), {
    name: undefined, email: undefined, picture: undefined,
  });
  assert.equal(accountDisplay({ picture: "http://lh3.googleusercontent.com/a" }).picture, undefined);
  assert.equal(accountDisplay({ picture: "https://lh3.googleusercontent.com@evil.example/a" }).picture, undefined);
});
