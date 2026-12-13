import { getBackendJson } from "@/lib/backend";
import { isRecommendation, readOptionalEvidence } from "@/lib/career";
import { publicDemo } from "@/lib/demo-access";
import { readJsonBody } from "@/lib/json-body";
import { canReadDemo, configuredDemoProfileId, isLocalRequest } from "@/lib/local-demo";
import { isRecord } from "@/lib/profile-edit";
import type { Recommendation } from "@/types/career";

export const maxDuration = 60;
const uuid = /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i;

type Reply = { assistant_response: string; conversation_id?: string | null; recommendations: Recommendation[]; error?: { code: string } | null };

function isReply(value: unknown): value is Reply {
  return isRecord(value) && typeof value.assistant_response === "string" && Array.isArray(value.recommendations)
    && value.recommendations.every(isRecommendation)
    && (value.conversation_id == null || (typeof value.conversation_id === "string" && uuid.test(value.conversation_id)))
    && (value.error == null || (isRecord(value.error) && typeof value.error.code === "string"));
}

function isHistory(value: unknown): value is { messages: { role: "assistant" | "user"; content: string }[] } {
  return isRecord(value) && Array.isArray(value.messages) && value.messages.every((message: unknown) =>
    isRecord(message) && ["user", "assistant"].includes(String(message.role)) && typeof message.content === "string");
}

function json(value: object, status = 200) {
  return Response.json(value, { status, headers: { "Cache-Control": "no-store" } });
}

export async function POST(request: Request) {
  const published = publicDemo();
  if (!request.headers.get("origin") || !canReadDemo(request.headers, "POST")) return json({ error: "Request denied." }, 403);
  const payload = await readJsonBody(request, 8192);
  if (new URL(request.url).search || request.headers.get("content-type")?.split(";")[0].trim() !== "application/json"
      || payload.kind !== "ok" || !isRecord(payload.value)) return json({ error: "Send a message as JSON." }, 422);
  const { message, conversation_id: thread } = payload.value;
  if (Object.keys(payload.value).some((key) => key !== "message" && (published || key !== "conversation_id"))
      || typeof message !== "string" || !message.trim() || message.length > (published ? 500 : 2000)
      || (thread !== undefined && (typeof thread !== "string" || !uuid.test(thread)))) {
    return json({ error: "Send a valid message without profile identifiers." }, 422);
  }
  const id = published ? undefined : configuredDemoProfileId();
  if (!published && !id) return json({ error: "Configure the local demo profile or use Guided Mode." }, 503);
  const result = await getBackendJson(published ? "/api/demo/chat" : "/api/agent/chat", isReply, {
    json: published ? { message } : { message, profile_id: id, conversation_id: thread },
    timeoutMs: 55000, readAgentError: true,
  });
  if (result.kind !== "ok") {
    const status = result.kind === "http-error" ? result.status : 503;
    if (status === 429) return json({ error: "AI demo limit reached. Try later or use Guided Mode." }, 429);
    if (!published && (status === 404 || status === 409)) return json({ error: "This conversation could not be loaded. Start a new one or try again." }, status);
    return json({ error: "AI Conversation Mode is unavailable. Try Guided Mode." }, 503);
  }
  const { assistant_response, recommendations, conversation_id, error } = result.data;
  if (error?.code === "model_rate_limited") return json({ error: assistant_response }, 429);
  if (error && ["conversation_busy", "conversation_incomplete"].includes(error.code)) {
    return json({ error: assistant_response }, 409);
  }
  if (error && ["agent_not_configured", "model_unavailable", "model_authentication_failed", "checkpoint_unavailable", "tool_unavailable"].includes(error.code)) {
    return json({ error: assistant_response }, 503);
  }
  return json({ assistant_response, recommendations: recommendations.map(readOptionalEvidence),
    conversation_id: published ? undefined : conversation_id });
}

export async function GET(request: Request) {
  if (publicDemo() || !isLocalRequest(request.headers)) return json({ error: "Request denied." }, 403);
  const id = configuredDemoProfileId();
  const thread = new URL(request.url).searchParams.get("conversation_id");
  if (!id || !thread || !uuid.test(thread)) return json({ error: "Conversation unavailable." }, 404);
  const result = await getBackendJson(`/api/agent/conversations/${thread}/messages?profile_id=${id}`, isHistory, { timeoutMs: 8000 });
  return result.kind === "ok" ? json({ messages: result.data.messages.slice(-40) }) : json({ error: "Conversation unavailable." }, 503);
}
