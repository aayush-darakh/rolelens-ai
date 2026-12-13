import { checkBackendHealth } from "@/lib/health";
import { allowsPublicRequest, publicDemo } from "@/lib/demo-access";

export async function GET(request: Request) {
  if (publicDemo() && !allowsPublicRequest(request.headers)) return new Response(null, { status: 403 });
  const health = await checkBackendHealth();
  return Response.json(health, { headers: { "Cache-Control": "no-store" } });
}
