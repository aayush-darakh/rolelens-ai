import "server-only";

import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { isSearchResult, searchResultsView } from "@/lib/career";
import { careerReply } from "@/lib/career-response";
import { isCandidateProfile, isStoredHistory, preferenceHistoryView, profileView } from "@/lib/demo-profile";
import { readJsonBody } from "@/lib/json-body";
import { isRecord } from "@/lib/profile-edit";
import type { CareerError, CareerResult, SearchInput } from "@/types/career";
import type { ProfileIssues } from "@/types/profile";

type Session = Awaited<ReturnType<typeof getSessionReference>>;
type Action = "profile" | "profile/update" | "history" | "recommendations";

const signIn = { code: "authentication_required", message: "Sign in to use your candidate workspace." } as const;
const invalidResponse = { ok: false, error: { code: "backend_error", message: "The workspace returned an unexpected response. Try again." } } as const;

function serviceError(status?: number): CareerError {
  if (status === 401) return signIn;
  if (status === 403) return { code: "candidate_required", message: "This workspace requires a candidate account." };
  if (status === 422) return { code: "invalid_profile_constraints", message: "Review your preferences and mandatory requirements." };
  return { code: "backend_unavailable", message: "The workspace is unavailable. Try again." };
}

async function candidateRequest(session: Session, action: Action, data?: object): Promise<CareerResult<unknown>> {
  if (!session) return { ok: false, error: signIn };
  const payload = { session_id: session.sessionId };
  const response = await sendToAccountService(session.config, `candidate/${action}`,
    data ? { payload, data } : payload, action === "recommendations" ? 60000 : 8000);
  if (!response?.ok) return { ok: false, error: serviceError(response?.status) };
  try {
    return { ok: true, data: await response.json() };
  } catch {
    return invalidResponse;
  }
}

export async function readCandidateProfile(session: Session) {
  const result = await candidateRequest(session, "profile");
  if (!result.ok) return result;
  const data = result.data;
  if (!isRecord(data)) return invalidResponse;
  const completed = data.onboarding_completed_at;
  if (!(completed === null || typeof completed === "string") || !isCandidateProfile(data)) return invalidResponse;
  return { ok: true, data: { profile: profileView(data), onboarded: completed !== null } } as const;
}

export async function updateCandidateProfile(session: Session, changes: object) {
  const result = await candidateRequest(session, "profile/update", changes);
  if (!result.ok) return result;
  const data = result.data;
  if (!isRecord(data) || typeof data.changed !== "boolean" || !isCandidateProfile(data.profile)) return invalidResponse;
  return { ok: true, data: { profile: profileView(data.profile), changed: data.changed } } as const;
}

export async function readCandidateHistory(session: Session) {
  const result = await candidateRequest(session, "history");
  if (!result.ok) return result;
  return isStoredHistory(result.data)
    ? { ok: true, data: preferenceHistoryView(result.data) } as const
    : invalidResponse;
}

export async function searchCandidate(session: Session, input: SearchInput) {
  const result = await candidateRequest(session, "recommendations", input);
  if (!result.ok) return result;
  const data = result.data;
  if (!isSearchResult(data) || data.profile_id !== undefined || data.query !== input.query || data.total_returned > input.limit) {
    return invalidResponse;
  }
  return { ok: true, data: searchResultsView(data, input.include_exclusions) } as const;
}

export function candidateInputError(message: string, fields?: ProfileIssues) {
  return careerReply({ ok: false, error: { code: "invalid_input", message, fields } });
}

export async function readCandidateInput(request: Request, bytes: number) {
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
    return { error: candidateInputError("Send the request as JSON.") } as const;
  }
  const body = await readJsonBody(request, bytes);
  if (body.kind !== "ok") {
    return { error: candidateInputError(body.kind === "too-large" ? "The request is too large." : "The request body is not valid JSON.") } as const;
  }
  return { value: body.value } as const;
}
