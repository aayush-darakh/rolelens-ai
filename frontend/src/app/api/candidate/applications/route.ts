import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { readCandidateInput } from "@/lib/candidate";
import { isRecord } from "@/lib/profile-edit";

const actions = ["list", "create", "edit", "delete", "stats"] as const;

function reply(data: unknown, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: Request) {
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return reply({ error: "Sign in to manage applications." }, 401);
  if (new URL(request.url).search) return reply({ error: "Invalid application request." }, 422);
  const body = await readCandidateInput(request, 28_000);
  if (!isRecord(body.value)) return reply({ error: "Invalid application request." }, 422);
  const { action, ...data } = body.value;
  const target = actions.find((item) => item === action);
  if (!target) return reply({ error: "Invalid application request." }, 422);
  const result = await sendToAccountService(session.config, `candidate/applications/${target}`, {
    payload: { session_id: session.sessionId }, data,
  });
  if (result?.status === 204 && target === "delete") return reply({});
  if (result?.ok) {
    try { return reply(await result.json()); } catch { /* Use the unavailable response. */ }
  }
  switch (result?.status) {
    case 401: return reply({ error: "Your session expired. Sign in again." }, 401);
    case 403: return reply({ error: "A candidate account is required." }, 403);
    case 404: return reply({ error: "The application or catalog job was not found." }, 404);
    case 409: return reply({ error: "The application changed. Retry the action." }, 409);
    case 413:
    case 422: return reply({ error: "Check the application fields. Use valid dates and an HTTP or HTTPS URL without credentials." }, 422);
    default: return reply({ error: "Applications are unavailable. Try again." }, 503);
  }
}
