import type { Metadata } from "next";
import { headers } from "next/headers";
import { AssistantWelcome } from "@/components/assistant/assistant-welcome";
import { GuidedAssistant } from "@/components/assistant/guided-assistant";
import { Conversation } from "@/components/assistant/conversation";
import { DashboardShell } from "@/components/dashboard-shell";
import { canReadDemo } from "@/lib/local-demo";
import { guestProfileReadOnly, publicDemo } from "@/lib/demo-access";

export const metadata: Metadata = { title: "Career Assistant | RoleLens AI" };

export default async function CareerAssistantPage() {
  const local = canReadDemo(await headers());
  const readOnly = publicDemo();
  return (
    <DashboardShell page="/assistant" title="Career Assistant">
      <AssistantWelcome available={local} />
      {local ? <>
        <Conversation readOnly={readOnly} />
        <section className="guided-mode assistant-mode-heading" id="guided-mode" aria-labelledby="guided-mode-title">
          <h2 id="guided-mode-title">Guided Mode</h2>
          <p>Use the RoleLens Search Engine to run deterministic searches and review your saved profile.</p>
        </section>
        <p className="guided-demo-notice muted-copy"><strong>Demo data</strong> — These are synthetic job listings, not active vacancies.</p>
        <GuidedAssistant readOnly={guestProfileReadOnly()} />
      </> : <div className="content-state" role="alert">The Career Assistant is available only in the local demo.</div>}
    </DashboardShell>
  );
}
