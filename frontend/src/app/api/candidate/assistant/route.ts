import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { isRecommendation, readOptionalEvidence } from "@/lib/career";
import { readJsonBody } from "@/lib/json-body";
import { isRecord } from "@/lib/profile-edit";

export const maxDuration = 35;
const actions = ["list", "history", "chat", "rename", "delete"] as const;

function reply(data: object, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: Request) {
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return reply({ error: "Sign in to open your conversations." }, 401);
  if (new URL(request.url).search || request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
    return reply({ error: "Send the conversation action as JSON." }, 422);
  }
  const body = await readJsonBody(request, 8192);
  if (body.kind !== "ok" || !isRecord(body.value)) return reply({ error: "Invalid conversation action." }, 422);
  const { action, ...data } = body.value;
  const target = actions.find((item) => item === action);
  if (!target) return reply({ error: "Invalid conversation action." }, 422);

  const result = await sendToAccountService(session.config, `candidate/assistant/${target}`, {
    payload: { session_id: session.sessionId }, data,
  }, target === "chat" ? 30000 : 8000);
  if (result?.status === 204 && target === "delete") return reply({});
  if (!result?.ok) {
    switch (result?.status) {
      case 401: return reply({ error: "Your session expired. Sign in to continue." }, 401);
      case 403: return reply({ error: "A candidate account is required." }, 403);
      case 404: return reply({ error: "Conversation not found." }, 404);
      case 409: return reply({ error: "The conversation is busy or has reached its message limit. Retry or start a new conversation." }, 409);
      case 422: return reply({ error: "Check the conversation message or title and try again." }, 422);
      case 429: return reply({ error: "AI is busy or has reached its request limit. Try Guided Mode." }, 429);
      default: return reply({ error: "The assistant is unavailable. Try Guided Mode." }, 503);
    }
  }

  try {
    const response: unknown = await result.json();
    if (!isRecord(response)) throw new Error("Invalid response");
    if (target === "chat") {
      const { conversation_id, assistant_response, recommendations } = response;
      if (typeof conversation_id !== "string" || typeof assistant_response !== "string" || !Array.isArray(recommendations)
        || !recommendations.every(isRecommendation)) throw new Error("Invalid reply");
      return reply({ conversation_id, assistant_response, recommendations: recommendations.map(readOptionalEvidence) });
    }
    return reply(response);
  } catch {
    return reply({ error: "The assistant is unavailable. Try Guided Mode." }, 503);
  }
}
