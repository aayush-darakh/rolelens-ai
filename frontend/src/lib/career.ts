import "server-only";

import { getBackendJson, type BackendResult } from "@/lib/backend";
import { configuredDemoProfileId } from "@/lib/local-demo";
import { publicDemo } from "@/lib/demo-access";
import type { CareerError, CareerResult, ExcludedJob, Recommendation, SearchInput, SearchResults } from "@/types/career";

export const demoNotConfigured = "Configure a valid ROLELENS_DEMO_PROFILE_ID in the frontend local environment.";
const auditLimit = 5;

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isStringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function isOptionalString(value: unknown) {
  return value == null || typeof value === "string";
}

function isUnitScore(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value) && value >= 0 && value <= 1;
}

export function isRecommendation(value: unknown): value is Recommendation {
  if (!isObject(value)) return false;
  return typeof value.job_id === "string" && typeof value.title === "string" && typeof value.company === "string"
    && [value.location, value.work_mode, value.employment_type].every(isOptionalString)
    && typeof value.is_synthetic === "boolean" && typeof value.rank === "number" && Number.isInteger(value.rank)
    && isUnitScore(value.ranking_score);
}

function isExcludedJob(value: unknown): value is ExcludedJob {
  return isObject(value) && typeof value.job_id === "string" && typeof value.title === "string"
    && Array.isArray(value.reasons) && value.reasons.every((reason) =>
      isObject(reason) && typeof reason.code === "string" && typeof reason.message === "string");
}

export function isSearchResult(value: unknown): value is SearchResults & { profile_id?: string } {
  return isObject(value) && typeof value.query === "string"
    && Array.isArray(value.results) && value.results.every(isRecommendation) && value.total_returned === value.results.length
    && isStringList(value.evaluated_constraints) && Array.isArray(value.exclusions) && value.exclusions.every(isExcludedJob);
}

export function searchResultsView(result: SearchResults, includeExclusions: boolean): SearchResults {
  return {
    query: result.query, total_returned: result.total_returned, evaluated_constraints: result.evaluated_constraints,
    results: result.results.map(readOptionalEvidence),
    exclusions: includeExclusions ? result.exclusions.slice(0, auditLimit) : [],
  };
}

export function readOptionalEvidence(result: Recommendation): Recommendation {
  const evidence = result.explanation;
  const scores = result.score_breakdown;
  const role = evidence?.preferred_role_alignment;
  return {
    job_id: result.job_id,
    rank: result.rank,
    title: result.title,
    company: result.company,
    location: result.location,
    work_mode: result.work_mode,
    employment_type: result.employment_type,
    is_synthetic: result.is_synthetic,
    ranking_score: result.ranking_score,
    score_breakdown: isObject(scores) ? {
      normalized_rrf: isUnitScore(scores.normalized_rrf) ? scores.normalized_rrf : undefined,
      required_skill_coverage: isUnitScore(scores.required_skill_coverage) ? scores.required_skill_coverage : undefined,
      preferred_skill_coverage: isUnitScore(scores.preferred_skill_coverage) ? scores.preferred_skill_coverage : undefined,
      preferred_role_relevance: isUnitScore(scores.preferred_role_relevance) ? scores.preferred_role_relevance : undefined,
    } : undefined,
    explanation: isObject(evidence) ? {
      matched_required_skills: isStringList(evidence.matched_required_skills) ? evidence.matched_required_skills : undefined,
      required_skills_not_listed: isStringList(evidence.required_skills_not_listed) ? evidence.required_skills_not_listed : undefined,
      matched_preferred_skills: isStringList(evidence.matched_preferred_skills) ? evidence.matched_preferred_skills : undefined,
      reasons: isStringList(evidence.reasons) ? evidence.reasons : undefined,
      preferred_role_alignment: isObject(role) ? {
        preferred_role: typeof role.preferred_role === "string" ? role.preferred_role : null,
        matched_title_terms: isStringList(role.matched_title_terms) ? role.matched_title_terms : undefined,
        score: typeof role.score === "number" && isUnitScore(role.score) ? role.score : undefined,
      } : undefined,
      satisfied_hard_constraints: Array.isArray(evidence.satisfied_hard_constraints)
        ? evidence.satisfied_hard_constraints.filter((rule) => isObject(rule) && typeof rule.constraint === "string" && typeof rule.message === "string")
        : undefined,
    } : undefined,
  };
}

export function errorFor(result: Exclude<BackendResult<unknown>, { kind: "ok" }>): CareerError {
  if (result.kind === "http-error" && result.status === 404) {
    return { code: "profile_not_found", message: "The configured demo profile was not found in FastAPI. Check the local profile configuration." };
  }
  if (result.kind === "http-error" && result.status === 422) {
    return { code: "invalid_profile_constraints", message: "FastAPI could not use the saved profile constraints. Check the profile configuration." };
  }
  if (result.kind === "unreachable" || (result.kind === "http-error" && result.status === 503)) {
    return { code: "backend_unavailable", message: "FastAPI or its search services are unavailable. Check the local backend and try again." };
  }
  return { code: "backend_error", message: "FastAPI returned an unexpected response. Try again." };
}

export async function searchDemoRecommendations(input: SearchInput): Promise<CareerResult<SearchResults>> {
  const published = publicDemo();
  const id = published ? undefined : configuredDemoProfileId();
  if (!published && !id) return { ok: false, error: { code: "demo_not_configured", message: demoNotConfigured } };
  const result = await getBackendJson(published ? "/api/demo/recommendations" : "/api/jobs/search/personalized", isSearchResult, {
    json: published ? input : { ...input, profile_id: id },
    timeoutMs: 60000,
  });
  if (result.kind !== "ok") return { ok: false, error: errorFor(result) };
  const { profile_id, query, results, total_returned } = result.data;
  if (profile_id !== id || query !== input.query || total_returned > input.limit ||
      (published && results.some((job) => !job.is_synthetic))) {
    return { ok: false, error: errorFor({ kind: "invalid-response" }) };
  }
  return { ok: true, data: searchResultsView(result.data, input.include_exclusions) };
}
