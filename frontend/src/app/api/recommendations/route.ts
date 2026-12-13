import { searchDemoRecommendations } from "@/lib/career";
import { careerReply } from "@/lib/career-response";
import { readJsonBody } from "@/lib/json-body";
import { canReadDemo } from "@/lib/local-demo";
import { parseSearchInput } from "@/lib/search-input";

export const maxDuration = 65;

function invalidInput(message: string) {
  return careerReply({ ok: false, error: { code: "invalid_input", message } });
}

export async function POST(request: Request) {
  if (!canReadDemo(request.headers, request.method)) {
    return careerReply({ ok: false, error: { code: "local_only", message: "Recommendations are available only in the local demo." } });
  }
  if (new URL(request.url).search) return invalidInput("Send search options in the request body.");
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
    return invalidInput("Send a search query as JSON.");
  }

  const body = await readJsonBody(request, 8192);
  if (body.kind === "too-large") return invalidInput("The search request is too large.");
  if (body.kind !== "ok") return invalidInput("The request body is not valid JSON.");
  const parsed = parseSearchInput(body.value);
  if ("message" in parsed) return invalidInput(parsed.message);
  return careerReply(await searchDemoRecommendations(parsed.input));
}
