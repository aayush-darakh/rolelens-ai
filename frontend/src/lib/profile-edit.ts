import type { CandidateProfile } from "@/types/career";
import type { ProfileDraft, ProfileField, ProfileIssues, ProfilePatch } from "@/types/profile";

export const workModes = ["remote", "hybrid", "onsite"] as const;
export const employmentTypes = ["internship", "full-time", "contract"] as const;

export const profileFields = {
  preferred_roles: { label: "Preferred roles", count: 50, length: 250 },
  candidate_skills: { label: "Technical skills", count: 100, length: 80 },
  location_preferences: { label: "Preferred locations", count: 50, length: 250 },
  work_mode_preferences: { label: "Preferred work modes", count: 20, options: workModes },
  "constraints.employment_types": { label: "Preferred employment types", count: 20, options: employmentTypes },
  "constraints.hard_constraints.locations": { label: "Allowed locations", count: 50, length: 250 },
  "constraints.hard_constraints.work_modes": { label: "Allowed work modes", count: 20, options: workModes },
  "constraints.hard_constraints.employment_types": { label: "Required employment types", count: 20, options: employmentTypes },
} satisfies Record<ProfileField, { label: string; count: number; length?: number; options?: readonly string[] }>;

const baseFields = ["preferred_roles", "candidate_skills", "location_preferences", "work_mode_preferences"] as const;
const hardFields = ["locations", "work_modes", "employment_types"] as const;
const softEmployment = "constraints.employment_types";
const hardLocations = "constraints.hard_constraints.locations";
const hardModes = "constraints.hard_constraints.work_modes";
const allowedKeys = [...baseFields, "constraints"];

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function sameValues(left: readonly string[], right: readonly string[]): boolean {
  return left.length === right.length && left.every((item, index) => item === right[index]);
}

export function toProfileDraft(profile: CandidateProfile): ProfileDraft {
  const hard = profile.constraints.hard_constraints;
  return {
    preferred_roles: profile.preferred_roles,
    candidate_skills: profile.candidate_skills,
    location_preferences: profile.location_preferences,
    work_mode_preferences: profile.work_mode_preferences,
    [softEmployment]: profile.constraints.employment_types ?? [],
    [hardLocations]: hard?.locations ?? [],
    [hardModes]: hard?.work_modes ?? [],
    "constraints.hard_constraints.employment_types": hard?.employment_types ?? [],
  };
}

export function diffProfile(before: ProfileDraft, after: ProfileDraft): ProfilePatch {
  const patch: ProfilePatch = {};
  for (const key of baseFields) {
    if (!sameValues(before[key], after[key])) patch[key] = after[key];
  }

  const constraints: NonNullable<ProfilePatch["constraints"]> = {};
  if (!sameValues(before[softEmployment], after[softEmployment])) constraints.employment_types = after[softEmployment];
  const hard: NonNullable<NonNullable<ProfilePatch["constraints"]>["hard_constraints"]> = {};
  for (const key of hardFields) {
    const field = `constraints.hard_constraints.${key}` as const;
    if (!sameValues(before[field], after[field])) hard[key] = after[field];
  }
  if (Object.keys(hard).length) constraints.hard_constraints = hard;
  if (Object.keys(constraints).length) patch.constraints = constraints;
  return patch;
}

export function hardConstraintIssues(draft: ProfileDraft): ProfileIssues {
  if (sameValues(draft[hardModes], ["remote"]) && draft[hardLocations].length) {
    return { [hardLocations]: "Remove the location restrictions or allow another work mode. Remote-only work cannot have a mandatory location." };
  }
  return {};
}

export function validateProfileList(field: ProfileField, value: unknown): { values: string[] } | { message: string } {
  const rule = profileFields[field];
  if (!Array.isArray(value) || value.length > rule.count) {
    return { message: `Enter up to ${rule.count} values.` };
  }
  const clean: string[] = [];
  for (const item of value) {
    if (typeof item !== "string" || /[\0\uD800-\uDFFF]/u.test(item) || !item.trim()) {
      return { message: "Enter a non-empty text value." };
    }
    const text = item.trim();
    if ("options" in rule) {
      const normalized = text.toLowerCase().replace(/[_\s-]+/g, "-");
      const option = normalized === "on-site" ? "onsite" : normalized;
      if (!rule.options.some((allowed) => allowed === option)) return { message: "Choose a supported option." };
      clean.push(option);
    } else {
      if ([...text].length > rule.length) return { message: `Each value must be ${rule.length} characters or fewer.` };
      if (field === hardLocations && text.split(",").some((part) => !part.trim())) {
        return { message: "Use a city or full location with a value on each side of every comma." };
      }
      clean.push(text);
    }
  }
  return { values: [...new Set(clean)] };
}

export function parseProfilePatch(value: unknown):
  { changes: Partial<ProfileDraft> } | { message: string; fields?: ProfileIssues } {
  if (!isRecord(value) || Object.keys(value).some((key) => !allowedKeys.some((allowed) => allowed === key))) {
    return { message: "Submit only supported profile fields." };
  }
  const constraints = "constraints" in value ? value.constraints : {};
  if (!isRecord(constraints) || Object.keys(constraints).some((key) => key !== "employment_types" && key !== "hard_constraints")) {
    return { message: "Submit only supported employment preferences and hard constraints." };
  }
  const hard = "hard_constraints" in constraints ? constraints.hard_constraints : {};
  if (!isRecord(hard) || Object.keys(hard).some((key) => !hardFields.some((allowed) => allowed === key))) {
    return { message: "Submit only supported mandatory locations, work modes, and employment types." };
  }

  const changes: Partial<ProfileDraft> = {};
  const fields: ProfileIssues = {};
  function readField(field: ProfileField, source: Record<string, unknown>, key: string) {
    if (!Object.hasOwn(source, key)) return;
    const result = validateProfileList(field, source[key]);
    if ("message" in result) fields[field] = result.message;
    else changes[field] = result.values;
  }
  for (const key of baseFields) readField(key, value, key);
  readField(softEmployment, constraints, "employment_types");
  for (const key of hardFields) readField(`constraints.hard_constraints.${key}`, hard, key);

  return Object.keys(fields).length ? { message: "Review the highlighted profile fields.", fields } : { changes };
}
