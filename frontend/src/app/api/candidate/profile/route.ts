import { getSessionReference } from "@/lib/auth";
import { candidateInputError, readCandidateInput, readCandidateProfile, updateCandidateProfile } from "@/lib/candidate";
import { careerReply } from "@/lib/career-response";
import { isRecord, parseProfilePatch } from "@/lib/profile-edit";

export async function GET(request: Request) {
  if (new URL(request.url).search) return candidateInputError("This route uses the signed-in candidate.");
  const result = await readCandidateProfile(await getSessionReference(request.headers));
  return careerReply(result.ok ? { ok: true, data: result.data.profile } : result);
}

export async function POST(request: Request) {
  if (new URL(request.url).search) return candidateInputError("This route uses the signed-in candidate.");
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return careerReply(await updateCandidateProfile(null, {}));
  const body = await readCandidateInput(request, 600000);
  if (body.error) return body.error;
  if (!isRecord(body.value)) return candidateInputError("Submit only supported profile fields.");
  const parsed = parseProfilePatch(body.value);
  if ("message" in parsed) return candidateInputError(parsed.message, parsed.fields);
  return careerReply(await updateCandidateProfile(session, body.value));
}
