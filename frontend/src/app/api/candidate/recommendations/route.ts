import { getSessionReference } from "@/lib/auth";
import { candidateInputError, readCandidateInput, searchCandidate } from "@/lib/candidate";
import { careerReply } from "@/lib/career-response";
import { parseSearchInput } from "@/lib/search-input";

export const maxDuration = 65;

export async function POST(request: Request) {
  if (new URL(request.url).search) return candidateInputError("Send search options in the request body.");
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return careerReply({ ok: false, error: { code: "authentication_required", message: "Sign in to use your candidate workspace." } });
  const body = await readCandidateInput(request, 8192);
  if (body.error) return body.error;
  const parsed = parseSearchInput(body.value);
  if ("message" in parsed) return candidateInputError(parsed.message);
  return careerReply(await searchCandidate(session, parsed.input));
}
