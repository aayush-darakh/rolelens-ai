import Link from "next/link";
import { AppearanceSelector } from "@/components/appearance-selector";

export default function PrivacyNoticePage() {
  return <main className="auth-page">
    <h1>Privacy notice</h1>
    <p>RoleLens uses your Google account identifier to sign you in. Your profile, preferences, saved jobs,
      tracked applications, notes, and saved conversations are associated with your RoleLens account.</p>
    <p>AI Conversation Mode sends your message and relevant conversation and profile context to Groq for processing.
      Guided Mode uses database search and ranking.</p>
    <p>Listings labeled Synthetic are fictional. Application Tracker records your progress and never submits an application.</p>
    <p>Account deletion removes your personal records from the active database. Shared jobs remain available.
      Required audit events are retained with your account references removed. Copies may remain in backups until the backups expire.</p>
    <div className="auth-actions"><Link href="/account/privacy">Manage account privacy</Link><Link href="/">Return to RoleLens</Link></div>
    <AppearanceSelector />
  </main>;
}
