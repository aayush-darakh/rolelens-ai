import "server-only";

import type { CareerError, CareerResult } from "@/types/career";

const errorStatus: Record<CareerError["code"], number> = {
  local_only: 403,
  invalid_input: 422,
  demo_not_configured: 503,
  profile_not_found: 404,
  backend_unavailable: 503,
  invalid_profile_constraints: 422,
  backend_error: 502,
  authentication_required: 401,
  candidate_required: 403,
};

export function careerReply<T>(result: CareerResult<T>) {
  return Response.json(result, {
    status: result.ok ? 200 : errorStatus[result.error.code],
    headers: { "Cache-Control": "no-store" },
  });
}
