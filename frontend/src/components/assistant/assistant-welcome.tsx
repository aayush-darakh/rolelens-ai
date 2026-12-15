import { OrbitArtwork } from "@/components/orbit-artwork";

export function AssistantWelcome({ personal = false, available }: { personal?: boolean; available: boolean }) {
  return (
    <section className="detail-card career-intro assistant-welcome" aria-labelledby="assistant-welcome-title">
      <div className="career-intro-copy">
        <p className="core-label">Career Assistant</p>
        <h1 id="assistant-welcome-title">Where to next?</h1>
        <p className="intro-lead">Find opportunities, understand your matches and manage your saved preferences.</p>
        {available && <div className="profile-actions intro-actions">
          <a className="primary-link" href="#ai-conversation">AI Conversation Mode</a>
          <a className="secondary-link" href={personal ? "#candidate-guided" : "#guided-mode"}>Guided Mode</a>
        </div>}
      </div>
      <OrbitArtwork />
    </section>
  );
}
