import type { CandidateProfile, CareerResult, SearchInput, SearchResults } from "@/types/career";

export async function requestCareer<T>(path: "/api/profile" | "/api/profile/history" | "/api/recommendations"
  | "/api/candidate/profile" | "/api/candidate/history" | "/api/candidate/recommendations",
fallback: string, init?: RequestInit): Promise<CareerResult<T>> {
  try {
    const response = await fetch(path, { ...init, cache: "no-store" });
    const result: CareerResult<T> = await response.json();
    if (response.ok ? result.ok === true : result.ok === false && typeof result.error?.message === "string") return result;
  } catch {
    // Transport and malformed response failures share a safe fallback.
  }
  return { ok: false, error: { code: "backend_unavailable", message: fallback } };
}

export function requestRecommendations(input: SearchInput, personal = false) {
  return requestCareer<SearchResults>(personal ? "/api/candidate/recommendations" : "/api/recommendations", "The dashboard could not complete the search. Try again.", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
}

export function requestCandidateProfile(personal = false) {
  return requestCareer<CandidateProfile>(personal ? "/api/candidate/profile" : "/api/profile", "The dashboard could not load the profile. Try again.");
}
