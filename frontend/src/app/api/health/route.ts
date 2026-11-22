import { checkBackendHealth } from "@/lib/health";

export async function GET() {
  const health = await checkBackendHealth();
  return Response.json(health, { headers: { "Cache-Control": "no-store" } });
}
