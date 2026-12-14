import { NextResponse, type NextRequest } from "next/server";
import { allowsPublicRequest, publicDemo } from "@/lib/demo-access";
import { AUTH_WRITES } from "@/lib/auth-policy";

export function proxy(request: NextRequest) {
  const mode = process.env.ROLELENS_PUBLIC_DEMO;
  if (mode === undefined || mode === "0") return NextResponse.next();
  if (!publicDemo() || !allowsPublicRequest(request.headers, request.method)) {
    return new NextResponse("Forbidden", { status: 403 });
  }
  const path = request.nextUrl.pathname;
  if (path === "/_next/image" || (request.method === "POST"
      && !["/api/assistant", "/api/recommendations", "/api/candidate/profile",
        "/api/candidate/recommendations", "/api/candidate/assistant", "/api/candidate/bookmarks",
        "/api/candidate/applications", "/api/admin", ...AUTH_WRITES].includes(path))) {
    return new NextResponse("Forbidden", { status: 403 });
  }
  return NextResponse.next();
}
