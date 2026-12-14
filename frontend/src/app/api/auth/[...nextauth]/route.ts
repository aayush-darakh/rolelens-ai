import type { NextRequest } from "next/server";
import { createAuthentication } from "@/lib/auth";
import { allowsAuthRequest, authConfig, AUTH_WRITES } from "@/lib/auth-policy";

async function handle(request: NextRequest, method: "GET" | "POST") {
  const config = authConfig();
  if (!config) return new Response("Not found", { status: 404 });
  if (!allowsAuthRequest(request.headers, config.origin, method)
      || (method === "POST" && !AUTH_WRITES.includes(request.nextUrl.pathname))) {
    return new Response("Forbidden", { status: 403 });
  }
  return createAuthentication(config).handlers[method](request);
}

export const GET = (request: NextRequest) => handle(request, "GET");
export const POST = (request: NextRequest) => handle(request, "POST");
