"use client";

import { useState, type FormEvent } from "react";
import { AuthAction } from "@/components/auth-actions";

const confirmation = "DELETE MY ACCOUNT";

export function AccountDeletion({ accountId }: { accountId: string }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function erase(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (value !== confirmation || busy) return;
    setError("");
    setBusy(true);
    try {
      const result = await fetch("/api/candidate/account-delete", {
        method: "POST", cache: "no-store", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirmation: value }),
      });
      if (result.status === 204) {
        window.location.replace("/");
        return;
      }
      const body = await result.json();
      setError(body.error ?? "Account deletion could not be confirmed.");
    } catch {
      setError("Account deletion could not be confirmed.");
    }
    setBusy(false);
  }

  return <section className="detail-card tracker">
    <h2 className="section-title">Delete account</h2>
    <p className="saved-job-description">Account <strong>{accountId}</strong></p>
    <p>This permanently deletes your profile, preferences, saved jobs, tracked applications and conversations and signs you out everywhere.</p>
    <p>Deletion requires a Google sign-in within the last 10 minutes.</p>
    <div><AuthAction reauthenticate /></div>
    <form className="search-form" onSubmit={(event) => void erase(event)}>
      <label htmlFor="delete-confirmation">Type {confirmation} to confirm</label>
      <input id="delete-confirmation" value={value} maxLength={17} onChange={(event) => setValue(event.target.value)}
        required autoComplete="off" disabled={busy} />
      <button type="submit" className="secondary-link" disabled={busy || value !== confirmation}>
        {busy ? "Deleting…" : "Delete account permanently"}
      </button>
      {error && <p className="field-error" role="alert">{error}</p>}
    </form>
  </section>;
}
