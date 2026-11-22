import type { CandidateProfile } from "@/types/career";

type Constraints = CandidateProfile["constraints"];

export type ProfilePatch = Partial<Omit<CandidateProfile, "constraints">> & {
  constraints?: Pick<Constraints, "employment_types" | "hard_constraints">;
};

export type ProfileField = keyof Omit<CandidateProfile, "constraints">
  | "constraints.employment_types"
  | `constraints.hard_constraints.${keyof NonNullable<Constraints["hard_constraints"]>}`;

export type ProfileDraft = Record<ProfileField, string[]>;
export type ProfileIssues = Partial<Record<ProfileField, string>>;

export type ProfileSave = { profile: CandidateProfile; changed: boolean };

export type PreferenceHistoryEntry = {
  changed_at: string;
  field: ProfileField;
  previous: string[];
  current: string[];
};
