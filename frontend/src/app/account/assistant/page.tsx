import { CandidateConversation } from "@/components/assistant/candidate-conversation";
import { GuidedAssistant } from "@/components/assistant/guided-assistant";
import { DashboardShell } from "@/components/dashboard-shell";
import { loadCandidateProfile } from "@/lib/candidate-page";

export const dynamic = "force-dynamic";

export default async function CandidateAssistantPage() {
  const result = await loadCandidateProfile();
  return (
    <DashboardShell page="/account/assistant" title="Career Assistant">
      <div className="page-heading">
        <div><h1 className="editorial-heading">Career Assistant</h1><p>Find matching jobs, ask follow-up questions, and manage your preferences.</p></div>
        {result.ok && <a className="secondary-link" href="#candidate-guided">Go to Guided Mode</a>}
      </div>
      {result.ok ? <>
        <p className="demo-notice">AI Conversation Mode may send relevant messages and profile context to Groq. Guided Mode uses database search and ranking.</p>
        <CandidateConversation />
        <section className="guided-mode" id="candidate-guided" aria-labelledby="candidate-guided-title">
          <h2 id="candidate-guided-title" className="section-title">Guided Mode</h2>
          <p>Search with your saved profile, review the evidence, and manage preferences without an AI request.</p>
        </section>
        <GuidedAssistant personal />
      </> : <p className="content-state content-state-error" role="alert">{result.error.message}</p>}
    </DashboardShell>
  );
}
