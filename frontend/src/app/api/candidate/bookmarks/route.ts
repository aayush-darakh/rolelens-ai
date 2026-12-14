import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { readCandidateInput } from "@/lib/candidate";
import { isRecord } from "@/lib/profile-edit";

const actions = ["save", "remove", "status", "list"] as const;

function reply(data: unknown, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: Request) {
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return reply({ error: "Sign in to manage saved jobs." }, 401);
  if (new URL(request.url).search) return reply({ error: "Invalid bookmark request." }, 422);
  const body = await readCandidateInput(request, 4096);
  if (!isRecord(body.value)) return reply({ error: "Invalid bookmark request." }, 422);
  const { action, ...data } = body.value;
  const target = actions.find((value) => value === action);
  if (!target) return reply({ error: "Invalid bookmark request." }, 422);
  const result = await sendToAccountService(session.config, `candidate/bookmarks/${target}`, {
    payload: { session_id: session.sessionId }, data,
  });
  if (result?.ok) {
    try { return reply(await result.json()); } catch { /* Use the unavailable response. */ }
  }
  switch (result?.status) {
    case 401: return reply({ error: "Your session expired. Sign in again." }, 401);
    case 403: return reply({ error: "A candidate account is required." }, 403);
    case 404: return reply({ error: "The job or saved page is no longer available." }, 404);
    case 409: return reply({ error: "This job is inactive or no longer meets your mandatory requirements." }, 409);
    case 422: return reply({ error: "Check the bookmark request or your mandatory requirements." }, 422);
    default: return reply({ error: "Saved jobs are unavailable. Try again." }, 503);
  }
}
