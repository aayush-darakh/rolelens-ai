import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { adminActions } from "@/lib/admin";
import { readCandidateInput } from "@/lib/candidate";
import { isRecord } from "@/lib/profile-edit";

function reply(data: unknown, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: Request) {
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return reply({ error: "Sign in to open the administrator workspace." }, 401);
  if (new URL(request.url).search) return reply({ error: "Invalid administrator request." }, 422);
  const body = await readCandidateInput(request, 149_000);
  if (!isRecord(body.value)) return reply({ error: "Invalid administrator request." }, 422);
  const { action, ...data } = body.value;
  const target = adminActions.find((name) => name === action);
  if (!target) return reply({ error: "Invalid administrator request." }, 422);
  const result = await sendToAccountService(session.config, `admin/${target}`, {
    payload: { session_id: session.sessionId }, data,
  }, target === "job-embed" ? 25000 : 8000);
  if (result?.ok) {
    try { return reply(await result.json()); } catch { /* Use the unavailable response. */ }
  }
  switch (result?.status) {
    case 401: return reply({ error: "Your session expired. Sign in again." }, 401);
    case 403: return reply({ error: "An administrator account is required." }, 403);
    case 404: return reply({ error: "The candidate account or job could not be found." }, 404);
    case 409: return reply({ error: "That source and source job ID are already in the catalog." }, 409);
    case 413:
    case 422: return reply({ error: "Check the supplied fields and try again." }, 422);
    case 429: return reply({ error: "An embedding is already being generated. Try again shortly." }, 429);
    default: return reply({ error: target === "job-embed" ? "Prepared ONNX embeddings are unavailable." : "Administrator data is unavailable." }, 503);
  }
}
