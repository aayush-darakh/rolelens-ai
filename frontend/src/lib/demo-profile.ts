import "server-only";

import { getBackendJson } from "@/lib/backend";
import { demoNotConfigured, errorFor } from "@/lib/career";
import { configuredDemoProfileId } from "@/lib/local-demo";
import { publicDemo } from "@/lib/demo-access";
import { diffProfile, hardConstraintIssues, isRecord, sameValues, toProfileDraft } from "@/lib/profile-edit";
import type { CandidateProfile, CareerResult } from "@/types/career";
import type { PreferenceHistoryEntry, ProfileDraft, ProfileField, ProfileSave } from "@/types/profile";

type StoredProfile = CandidateProfile & { id: string; updated_at: string };
type StoredEvent = {
  user_profile_id: string;
  changed_field: string;
  changed_at: string;
  previous_value: unknown;
  new_value: unknown;
};

const profileFields = ["preferred_roles", "candidate_skills", "location_preferences", "work_mode_preferences"] as const;
const hardFields = ["locations", "work_modes", "employment_types"] as const;
const missingProfile = { ok: false, error: { code: "demo_not_configured", message: demoNotConfigured } } as const;
const unexpectedProfile = { ok: false, error: errorFor({ kind: "invalid-response" }) } as const;

function isStringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

export function isCandidateProfile(value: unknown): value is CandidateProfile {
  if (!isRecord(value) || !isRecord(value.constraints)) return false;
  const hard = value.constraints.hard_constraints;
  return profileFields.every((field) => isStringList(value[field]))
    && (value.constraints.employment_types === undefined || isStringList(value.constraints.employment_types))
    && (hard === undefined || (isRecord(hard) && hardFields.every((field) => hard[field] === undefined || isStringList(hard[field]))));
}

function isStoredProfile(value: unknown): value is StoredProfile {
  return isRecord(value) && typeof value.id === "string" && typeof value.updated_at === "string" && isCandidateProfile(value);
}

export function isStoredHistory(value: unknown): value is StoredEvent[] {
  return Array.isArray(value) && value.every((event) => isRecord(event)
    && typeof event.user_profile_id === "string" && typeof event.changed_field === "string"
    && typeof event.changed_at === "string" && Number.isFinite(Date.parse(event.changed_at)));
}

export function profileView(profile: CandidateProfile): CandidateProfile {
  const { preferred_roles, candidate_skills, location_preferences, work_mode_preferences, constraints } = profile;
  const hard = constraints.hard_constraints;
  return { preferred_roles, candidate_skills, location_preferences, work_mode_preferences, constraints: {
    employment_types: constraints.employment_types,
    hard_constraints: hard ? { locations: hard.locations, work_modes: hard.work_modes, employment_types: hard.employment_types } : undefined,
    visa_sponsorship: typeof constraints.visa_sponsorship === "boolean" ? constraints.visa_sponsorship : undefined,
  } };
}

async function readProfile(id: string): Promise<CareerResult<StoredProfile>> {
  const result = await getBackendJson(`/api/profiles/${id}`, isStoredProfile, { timeoutMs: 5000 });
  if (result.kind !== "ok") return { ok: false, error: errorFor(result) };
  return result.data.id === id ? { ok: true, data: result.data } : unexpectedProfile;
}

export async function fetchDemoProfile(): Promise<CareerResult<CandidateProfile>> {
  if (publicDemo()) {
    const result = await getBackendJson("/api/demo/profile", isCandidateProfile, { timeoutMs: 8000 });
    return result.kind === "ok" ? { ok: true, data: profileView(result.data) } : { ok: false, error: errorFor(result) };
  }
  const id = configuredDemoProfileId();
  if (!id) return missingProfile;
  const result = await readProfile(id);
  return result.ok ? { ok: true, data: profileView(result.data) } : result;
}

export async function updateDemoProfile(changes: Partial<ProfileDraft>): Promise<CareerResult<ProfileSave>> {
  const id = configuredDemoProfileId();
  if (!id) return missingProfile;
  const current = await readProfile(id);
  if (!current.ok) return current;
  const before = toProfileDraft(current.data);
  const draft = { ...before, ...changes };
  const patch = diffProfile(before, draft);
  if (!Object.keys(patch).length) {
    return { ok: true, data: { profile: profileView(current.data), changed: false } };
  }
  const fields = hardConstraintIssues(draft);
  if (Object.keys(fields).length) {
    return { ok: false, error: { code: "invalid_profile_constraints", message: "Review the highlighted mandatory requirements.", fields } };
  }
  const result = await getBackendJson(`/api/profiles/${id}`, isStoredProfile, {
    method: "PATCH", json: patch, timeoutMs: 5000,
  });
  if (result.kind !== "ok") return { ok: false, error: errorFor(result) };
  if (result.data.id !== id) return unexpectedProfile;
  return { ok: true, data: {
    profile: profileView(result.data), changed: result.data.updated_at !== current.data.updated_at,
  } };
}

function historyEntries(event: StoredEvent): PreferenceHistoryEntry[] {
  const entries: PreferenceHistoryEntry[] = [];
  function add(field: ProfileField, previousValue: unknown, currentValue: unknown) {
    const previous = isStringList(previousValue) ? previousValue : [];
    const current = isStringList(currentValue) ? currentValue : [];
    if (!sameValues(previous, current)) entries.push({ field, previous, current, changed_at: event.changed_at });
  }

  const field = profileFields.find((field) => field === event.changed_field);
  if (field) add(field, event.previous_value, event.new_value);
  if (event.changed_field === "constraints") {
    const previous = isRecord(event.previous_value) ? event.previous_value : {};
    const current = isRecord(event.new_value) ? event.new_value : {};
    const previousHard = isRecord(previous.hard_constraints) ? previous.hard_constraints : {};
    const currentHard = isRecord(current.hard_constraints) ? current.hard_constraints : {};
    add("constraints.employment_types", previous.employment_types, current.employment_types);
    for (const key of hardFields) add(`constraints.hard_constraints.${key}`, previousHard[key], currentHard[key]);
  }
  return entries;
}

export function preferenceHistoryView(events: StoredEvent[]): PreferenceHistoryEntry[] {
  return events.toReversed().flatMap(historyEntries);
}

export async function fetchDemoProfileHistory(): Promise<CareerResult<PreferenceHistoryEntry[]>> {
  const id = configuredDemoProfileId();
  if (!id) return missingProfile;
  const result = await getBackendJson(`/api/profiles/${id}/history`, isStoredHistory, { timeoutMs: 5000 });
  if (result.kind !== "ok") return { ok: false, error: errorFor(result) };
  if (result.data.some((event) => event.user_profile_id !== id)) return unexpectedProfile;
  return { ok: true, data: preferenceHistoryView(result.data) };
}
