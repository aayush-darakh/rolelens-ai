import { careerReply } from "@/lib/career-response";
import { fetchDemoProfile, updateDemoProfile } from "@/lib/demo-profile";
import { readJsonBody } from "@/lib/json-body";
import { canReadDemo } from "@/lib/local-demo";
import { guestProfileReadOnly } from "@/lib/demo-access";
import { parseProfilePatch } from "@/lib/profile-edit";
import type { ProfileIssues } from "@/types/profile";

function invalidInput(message: string, fields?: ProfileIssues) {
  return careerReply({ ok: false, error: { code: "invalid_input", message, fields } });
}

function authorize(request: Request) {
  if (!canReadDemo(request.headers, request.method)) {
    return careerReply({ ok: false, error: { code: "local_only", message: "The candidate profile is available only in the local demo." } });
  }
  if (new URL(request.url).search) return invalidInput("This route uses the configured demo profile.");
}

export async function GET(request: Request) {
  return authorize(request) ?? careerReply(await fetchDemoProfile());
}

export async function PATCH(request: Request) {
  if (guestProfileReadOnly()) return new Response(null, { status: 403 });
  const denied = authorize(request);
  if (denied) return denied;
  if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
    return invalidInput("Send profile changes as JSON.");
  }
  const body = await readJsonBody(request, 600000);
  if (body.kind === "too-large") return invalidInput("The profile request is too large.");
  if (body.kind !== "ok") return invalidInput("The request body is not valid JSON.");
  const parsed = parseProfilePatch(body.value);
  if ("message" in parsed) return invalidInput(parsed.message, parsed.fields);
  return careerReply(await updateDemoProfile(parsed.changes));
}
