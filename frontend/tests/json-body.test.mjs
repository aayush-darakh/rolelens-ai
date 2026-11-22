import assert from "node:assert/strict";
import test from "node:test";
import { readJsonBody } from "../src/lib/json-body.ts";

function request(body) {
  return new Request("http://localhost/api/profile", { method: "PATCH", body, duplex: "half" });
}

test("reads split UTF-8 JSON at the exact byte limit", async () => {
  const bytes = new TextEncoder().encode('{"role":"á"}');
  const body = new ReadableStream({ start(controller) {
    controller.enqueue(bytes.slice(0, 10));
    controller.enqueue(bytes.slice(10));
    controller.close();
  } });
  assert.deepEqual(await readJsonBody(request(body), bytes.length), { kind: "ok", value: { role: "á" } });
});

test("counts bytes and cancels the stream when it exceeds the limit", async () => {
  let cancelled = false;
  const body = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('"áá"'));
    },
    cancel() { cancelled = true; },
  });
  assert.deepEqual(await readJsonBody(request(body), 5), { kind: "too-large" });
  assert(cancelled);
});

test("rejects missing, malformed, and invalid UTF-8 bodies", async () => {
  for (const body of [undefined, "{", new Uint8Array([34, 255, 34])]) {
    assert.deepEqual(await readJsonBody(request(body), 50), { kind: "invalid" });
  }
});
