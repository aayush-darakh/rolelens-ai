"use client";

import { useEffect, useRef, useState } from "react";
import { bookmarkChanged, bookmarkRequest, checkBookmark } from "@/lib/bookmarks";

export function BookmarkButton({ jobId, title }: { jobId: string; title: string }) {
  const [saved, setSaved] = useState<boolean | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(true);
  const version = useRef(0);

  async function refresh() {
    const requested = ++version.current;
    setBusy(true);
    setError("");
    const value = await checkBookmark(jobId);
    if (version.current !== requested) return;
    setSaved(value);
    if (value === null) setError("Bookmark status unavailable.");
    setBusy(false);
  }

  useEffect(() => {
    let active = true;
    const requested = version.current;
    void checkBookmark(jobId).then((value) => {
      if (!active || version.current !== requested) return;
      setSaved(value);
      if (value === null) setError("Bookmark status unavailable.");
      setBusy(false);
    });
    function apply(event: Event) {
      const { id, saved } = (event as CustomEvent<{ id: string; saved: boolean }>).detail;
      if (id !== jobId) return;
      version.current += 1;
      setSaved(saved);
      setError("");
      setBusy(false);
    }
    window.addEventListener(bookmarkChanged, apply);
    return () => { active = false; window.removeEventListener(bookmarkChanged, apply); };
  }, [jobId]);

  async function toggle() {
    if (saved === null) return refresh();
    setBusy(true);
    setError("");
    try {
      const result = await bookmarkRequest<{ saved: boolean }>(saved ? "remove" : "save", { job_id: jobId });
      window.dispatchEvent(new CustomEvent(bookmarkChanged, { detail: { id: jobId, saved: result.saved } }));
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Could not change bookmark.");
    } finally {
      setBusy(false);
    }
  }

  const label = busy ? "Working…" : saved === null ? "Retry bookmark status" : saved ? "Saved" : "Save job";
  return <div className="bookmark-action">
    <button type="button" className="secondary-link" disabled={busy} aria-pressed={saved ?? undefined}
      aria-label={saved ? `Remove bookmark for ${title}` : `${label} for ${title}`} onClick={() => void toggle()}>
      {label}
    </button>
    {error && <p role="alert" className="field-error">{error}</p>}
  </div>;
}
