import { NextResponse, type NextRequest } from "next/server";
import { validPersonalDetails } from "@/lib/account-settings";
import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { readJsonBody } from "@/lib/json-body";

const headers = { "Cache-Control": "private, no-store" };

function failure(error: string, status: number) {
  return NextResponse.json({ error }, { status, headers });
}

export async function POST(request: NextRequest) {
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return failure("Sign in again to save your personal details.", 401);
  if (request.nextUrl.search || request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
    return failure("Send personal details as JSON.", 422);
  }
  const body = await readJsonBody(request, 1900);
  if (body.kind === "too-large") return failure("The request is too large.", 413);
  if (body.kind !== "ok" || !validPersonalDetails(body.value)) {
    return failure("Only first name, surname, and date of birth can be changed here.", 422);
  }

  const response = await sendToAccountService(session.config, "account/details/update", {
    session_id: session.sessionId,
    details: body.value,
  });
  if (response?.status === 204) return new NextResponse(null, { status: 204, headers });
  if (response?.status === 401 || response?.status === 403) {
    return failure("Sign in again to save your personal details.", 401);
  }
  if (response?.status === 422) {
    return failure("Use names up to 80 characters and a valid date of birth that is not in the future.", 422);
  }
  return failure("Personal details could not be saved. Try again.", 503);
}
