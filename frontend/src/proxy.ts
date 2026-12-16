import { NextResponse, type NextRequest } from "next/server";
import { allowsPublicRequest, publicDemo } from "@/lib/demo-access";
import { AUTH_WRITES } from "@/lib/auth-policy";

export function proxy(request: NextRequest) {
  const mode = process.env.ROLELENS_PUBLIC_DEMO;
  const path = request.nextUrl.pathname;
  if (mode !== undefined && mode !== "0") {
    if (!publicDemo() || !allowsPublicRequest(request.headers, request.method)) {
      return new NextResponse("Forbidden", { status: 403 });
    }
    if (path === "/_next/image" || (request.method === "POST"
        && !["/api/assistant", "/api/recommendations", "/api/candidate/profile",
          "/api/candidate/recommendations", "/api/candidate/assistant", "/api/candidate/bookmarks",
          "/api/candidate/applications", "/api/candidate/account-delete", "/api/admin", "/api/account/settings", ...AUTH_WRITES].includes(path))) {
      return new NextResponse("Forbidden", { status: 403 });
    }
  }
  const response = NextResponse.next();
  if (/^\/(account|admin|api\/(account|candidate|auth|admin))(\/|$)/.test(path)) {
    response.headers.set("Cache-Control", "private, no-store");
  }
  return response;
}
