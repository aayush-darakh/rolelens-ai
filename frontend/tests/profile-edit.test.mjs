import assert from "node:assert/strict";
import test from "node:test";
import { diffProfile, hardConstraintIssues, parseProfilePatch, toProfileDraft, validateProfileList } from "../src/lib/profile-edit.ts";

const profile = {
  candidate_skills: ["fastapi", "python"],
  preferred_roles: ["Python Backend Engineer"],
  location_preferences: ["Bengaluru, India"],
  work_mode_preferences: ["hybrid"],
  constraints: {
    employment_types: ["contract"],
    hard_constraints: { work_modes: ["onsite"], employment_types: ["internship"], locations: ["Bengaluru"] },
    visa_sponsorship: true,
  },
};

test("patches contain only the changed fields and express explicit clears", () => {
  const original = toProfileDraft(profile);
  const updated = { ...original, candidate_skills: ["fastapi", "python", "Docker"], "constraints.hard_constraints.locations": [] };
  assert.deepEqual(diffProfile(original, updated), {
    candidate_skills: ["fastapi", "python", "Docker"], constraints: { hard_constraints: { locations: [] } },
  });
  assert.deepEqual(diffProfile(original, toProfileDraft(profile)), {});
  assert.deepEqual(original.candidate_skills, ["fastapi", "python"]);
});

test("the patch accepts categories and leaves skill alias normalization to FastAPI", () => {
  assert.deepEqual(parseProfilePatch({
    candidate_skills: [" JS ", "JavaScript"], work_mode_preferences: ["ON_SITE", "On Site"],
    constraints: { employment_types: ["Full Time"], hard_constraints: { locations: [] } },
  }), { changes: {
    candidate_skills: ["JS", "JavaScript"], work_mode_preferences: ["onsite"],
    "constraints.employment_types": ["full-time"], "constraints.hard_constraints.locations": [],
  } });
});

test("the validator rejects identities and unsupported settings at every level", () => {
  for (const payload of [
    { profile_id: "other" }, { id: "other" }, { constraints: { visa_sponsorship: false } },
    { constraints: { hard_constraints: { salary: ["100000"] } } }, { constraints: null }, [],
  ]) assert("message" in parseProfilePatch(payload));
});

test("validation errors are tied to the field and reject invalid locations and over-limit input", () => {
  const parsed = parseProfilePatch({ work_mode_preferences: ["anywhere"], candidate_skills: ["x".repeat(81)] });
  assert.deepEqual(Object.keys(parsed.fields).sort(), ["candidate_skills", "work_mode_preferences"]);
  assert("message" in validateProfileList("constraints.hard_constraints.locations", ["Bengaluru,"]));
  assert("message" in validateProfileList("preferred_roles", Array(51).fill("Engineer")));
  assert("message" in validateProfileList("candidate_skills", ["\0"]));
});

test("remote-only conflicts with a saved location, while mixed work mode keeps the location", () => {
  const before = toProfileDraft(profile);
  const remote = { ...before, "constraints.hard_constraints.work_modes": ["remote"] };
  assert.match(hardConstraintIssues(remote)["constraints.hard_constraints.locations"], /Remote-only/);
  assert.deepEqual(hardConstraintIssues({ ...remote, "constraints.hard_constraints.locations": [] }), {});
  assert.deepEqual(hardConstraintIssues({ ...remote, "constraints.hard_constraints.work_modes": ["remote", "onsite"] }), {});
});
