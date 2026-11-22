import type { Metadata } from "next";
import { headers } from "next/headers";
import { GuidedAssistant } from "@/components/assistant/guided-assistant";
import { DashboardShell } from "@/components/dashboard-shell";
import { isLocalRequest } from "@/lib/local-demo";

export const metadata: Metadata = { title: "Career Assistant | RoleLens AI" };

export default async function CareerAssistantPage() {
  const local = isLocalRequest(await headers());
  return (
    <DashboardShell page="/assistant" title="Career Assistant">
      <div className="page-heading">
        <div><h1>Career Assistant</h1><p>Find matching jobs, explore the evidence behind each result, and use your saved profile.</p></div>
      </div>
      {local ? <>
        <section className="guided-mode" aria-labelledby="guided-mode-title">
          <h2 id="guided-mode-title">Guided Mode — Powered by RoleLens Search Engine</h2>
          <p>Guided actions use deterministic search and profile services.</p>
        </section>
        <p className="guided-demo-notice muted-copy"><strong>Demo data</strong> — These are synthetic job listings, not active vacancies.</p>
        <GuidedAssistant />
      </> : <div className="content-state" role="alert">The Career Assistant is available only in the local demo.</div>}
    </DashboardShell>
  );
}
