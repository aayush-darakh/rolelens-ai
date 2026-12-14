import { NextResponse, type NextRequest } from "next/server";
import { getSessionReference, sendToAccountService } from "@/lib/auth";
import { readCandidateInput } from "@/lib/candidate";
import { isRecord } from "@/lib/profile-edit";

const confirmation = "DELETE MY ACCOUNT";
const cookieName = "__Secure-authjs.session-token";

function failure(message: string, status: number) {
  return NextResponse.json({ error: message }, { status, headers: { "Cache-Control": "private, no-store" } });
}

export async function POST(request: NextRequest) {
  const session = await getSessionReference(request.headers, "POST");
  if (!session) return failure("Sign in again before deleting your account.", 401);
  if (request.nextUrl.search) return failure("Invalid deletion request.", 422);
  const body = await readCandidateInput(request, 256);
  if (!isRecord(body.value) || Object.keys(body.value).length !== 1 || body.value.confirmation !== confirmation) {
    return failure("Enter the confirmation exactly as shown.", 422);
  }
  const response = await sendToAccountService(session.config, "candidate/account-delete", {
    payload: { session_id: session.sessionId }, data: { confirmation },
  }, 15000);
  if (response?.status !== 204) {
    if (response?.status === 401 || response?.status === 403) return failure("Sign in again before deleting your account.", response.status);
    return failure("Account deletion could not be confirmed. Try again.", 503);
  }

  const deleted = new NextResponse(null, { status: 204, headers: { "Cache-Control": "private, no-store" } });
  const names = request.cookies.getAll().map(({ name }) => name).filter((name) => /^__Secure-authjs\.session-token\.\d+$/.test(name));
  for (const name of [cookieName, ...names]) {
    deleted.cookies.set(name, "", { maxAge: 0, path: "/", secure: true, httpOnly: true, sameSite: "lax" });
  }
  return deleted;
}
