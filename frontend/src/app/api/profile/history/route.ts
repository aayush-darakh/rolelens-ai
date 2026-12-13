import { careerReply } from "@/lib/career-response";
import { fetchDemoProfileHistory } from "@/lib/demo-profile";
import { isLocalRequest } from "@/lib/local-demo";
import { publicDemo } from "@/lib/demo-access";

export async function GET(request: Request) {
  if (publicDemo() || !isLocalRequest(request.headers)) {
    return careerReply({ ok: false, error: { code: "local_only", message: "Preference history is available only in the local demo." } });
  }
  if (new URL(request.url).search) {
    return careerReply({ ok: false, error: { code: "invalid_input", message: "This route uses the configured demo profile." } });
  }
  return careerReply(await fetchDemoProfileHistory());
}
