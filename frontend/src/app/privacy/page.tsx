import Link from "next/link";
import { PublicPageHeader } from "@/components/public-page-header";

export default function PrivacyNoticePage() {
  return <div className="public-page">
    <PublicPageHeader />
    <main className="detail-card privacy-document">
      <h1>Privacy notice</h1>
      <section>
        <h2>Your RoleLens account</h2>
        <p>RoleLens uses your Google account identifier to sign you in. Your profile, preferences, saved jobs,
          tracked applications, notes, and saved conversations are associated with your RoleLens account.</p>
      </section>
      <section>
        <h2>Career Assistant</h2>
        <p>AI Conversation Mode sends your message and relevant conversation and profile context to Groq for processing.
          Guided Mode uses database search and ranking.</p>
      </section>
      <section>
        <h2>Listings and application tracking</h2>
        <p>Listings labeled Synthetic are fictional. Application Tracker records your progress and never submits an application.</p>
      </section>
      <section>
        <h2>Account deletion and retention</h2>
        <p>Account deletion removes your personal records from the active database. Shared jobs remain available.
          Required audit events are retained with your account references removed. Copies may remain in backups until the backups expire.</p>
      </section>
      <div className="profile-actions privacy-links">
        <Link className="primary-link" href="/account/privacy">Manage account privacy</Link>
        <Link className="secondary-link" href="/">Return to RoleLens</Link>
      </div>
    </main>
  </div>;
}
