"use client";

import Link from "next/link";
import { useState } from "react";
import { applicationRequest } from "@/lib/applications";

export function TrackApplicationButton({ jobId, title }: { jobId: string; title: string }) {
  const [pending, setPending] = useState(false);
  const [tracked, setTracked] = useState(false);
  const [error, setError] = useState("");

  async function track() {
    setPending(true);
    setError("");
    try {
      await applicationRequest("create", { job_id: jobId });
      setTracked(true);
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Could not track this application.");
    } finally {
      setPending(false);
    }
  }

  return <div className="bookmark-action">
    {tracked ? <Link className="secondary-link" href="/account/applications" prefetch={false}>View tracked application</Link>
      : <button className="secondary-link" type="button" disabled={pending} onClick={() => void track()}
          aria-label={`Track application for ${title}`}>{pending ? "Adding…" : "Track application"}</button>}
    {error && <p role="alert" className="field-error">{error}</p>}
  </div>;
}
