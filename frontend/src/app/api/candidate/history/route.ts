import { getSessionReference } from "@/lib/auth";
import { candidateInputError, readCandidateHistory } from "@/lib/candidate";
import { careerReply } from "@/lib/career-response";

export async function GET(request: Request) {
  if (new URL(request.url).search) return candidateInputError("This route uses the signed-in candidate.");
  return careerReply(await readCandidateHistory(await getSessionReference(request.headers)));
}
