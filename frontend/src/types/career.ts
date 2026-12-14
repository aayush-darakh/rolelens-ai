import type { ProfileIssues } from "@/types/profile";

export type CandidateProfile = {
  preferred_roles: string[];
  candidate_skills: string[];
  location_preferences: string[];
  work_mode_preferences: string[];
  constraints: {
    employment_types?: string[];
    hard_constraints?: {
      employment_types?: string[];
      locations?: string[];
      work_modes?: string[];
    };
    visa_sponsorship?: boolean;
  };
};

export type SearchInput = {
  query: string;
  limit: number;
  include_exclusions: boolean;
};

export type RankingComponents = {
  normalized_rrf: number;
  required_skill_coverage: number;
  preferred_skill_coverage: number;
  preferred_role_relevance: number;
};

type RoleAlignment = { preferred_role?: string | null; matched_title_terms?: string[]; score?: number };

export type RecommendationExplanation = {
  matched_required_skills?: string[];
  required_skills_not_listed?: string[];
  matched_preferred_skills?: string[];
  preferred_role_alignment?: RoleAlignment | null;
  satisfied_hard_constraints?: { constraint: string; message: string }[];
  reasons?: string[];
};

export type Recommendation = {
  job_id: string;
  rank: number;
  title: string;
  company: string;
  location?: string | null;
  work_mode?: string | null;
  employment_type?: string | null;
  is_synthetic: boolean;
  ranking_score: number;
  score_breakdown?: Partial<RankingComponents> | null;
  explanation?: RecommendationExplanation | null;
};

export type ExcludedJob = {
  job_id: string;
  title: string;
  reasons: { code: string; message: string }[];
};

export type SearchResults = {
  query: string;
  results: Recommendation[];
  total_returned: number;
  evaluated_constraints: string[];
  exclusions: ExcludedJob[];
};

export type CareerError = {
  code: "local_only" | "invalid_input" | "demo_not_configured" | "profile_not_found"
    | "backend_unavailable" | "invalid_profile_constraints" | "backend_error"
    | "authentication_required" | "candidate_required";
  message: string;
  fields?: ProfileIssues;
};

export type CareerResult<T> = { ok: true; data: T } | { ok: false; error: CareerError };
