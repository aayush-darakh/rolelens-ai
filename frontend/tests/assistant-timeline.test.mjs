import assert from "node:assert/strict";
import test from "node:test";
import { latestSelectableSearch, searchSummary, settleGuidedTurn } from "../src/lib/assistant-timeline.ts";

const pending = { id: 2, action: "Show My Profile", reply: { kind: "pending", message: "Loading" } };
const search = { id: 1, action: "Python roles", reply: { kind: "search", results: { results: [{ job_id: "sample" }] } } };

test("settling one turn leaves previous results and later actions intact", () => {
  const nextAction = { id: 3, action: "Explain", reply: { kind: "explanation", job: {} } };
  const reply = { kind: "error", message: "Backend unavailable" };
  const turns = [search, pending, nextAction];
  const settled = settleGuidedTurn(turns, 2, reply);
  assert.deepEqual(settled, [search, { ...pending, reply }, nextAction]);
  assert.equal(turns[1].reply.kind, "pending");
  assert.equal(settleGuidedTurn(settled, 2, { kind: "error", message: "Late response" })[1].reply, reply);
});

test("only a completed search with returned jobs enables selection", () => {
  const empty = { id: 4, action: "Search again", reply: { kind: "search", results: { results: [] } } };
  assert.equal(latestSelectableSearch([pending, empty]), undefined);
  assert.equal(latestSelectableSearch([search, pending, empty]), 1);
  assert.equal(latestSelectableSearch([search, empty, { ...search, id: 5 }]), 5);
});

test("summary reports the result count including the empty state", () => {
  assert.equal(searchSummary(0), "No eligible recommendations found.");
  assert.equal(searchSummary(1), "Found 1 eligible recommendation using your saved profile.");
  assert.equal(searchSummary(5), "Found 5 eligible recommendations using your saved profile.");
});
