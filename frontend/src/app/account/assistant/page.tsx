import { CandidateConversation } from "@/components/assistant/candidate-conversation";
import { AssistantWelcome } from "@/components/assistant/assistant-welcome";
import { GuidedAssistant } from "@/components/assistant/guided-assistant";
import { DashboardShell } from "@/components/dashboard-shell";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function CandidateAssistantPage() {
  const result = await loadCandidateProfile();
  return (
    <DashboardShell page="/account/assistant" title="Career Assistant">
      <AssistantWelcome personal available={result.ok} />
      {result.ok ? <>
        <CandidateConversation />
        <section className="guided-mode assistant-mode-heading" id="candidate-guided" aria-labelledby="candidate-guided-title">
          <h2 id="candidate-guided-title" className="section-title">Guided Mode</h2>
          <p>Search with your saved profile, review the evidence, and manage preferences without an AI request.</p>
        </section>
        <GuidedAssistant personal />
      </> : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
    </DashboardShell>
  );
}
