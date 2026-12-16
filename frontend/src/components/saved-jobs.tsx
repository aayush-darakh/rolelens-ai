"use client";

import { useEffect, useState } from "react";
import { Icon } from "@/components/icon";
import { TagList } from "@/components/tag-list";
import { TrackApplicationButton } from "@/components/track-application-button";
import { bookmarkChanged, bookmarkRequest } from "@/lib/bookmarks";
import { displayCategory } from "@/lib/display";

type SavedJob = {
  job: {
    id: string; title: string; company: string; description: string; location: string | null;
    work_mode: string | null; employment_type: string | null; is_active: boolean; is_synthetic: boolean;
  };
  matched_skills: string[] | null;
  missing_skills: string[] | null;
};
type Page = { items: SavedJob[]; next_cursor: string | null };

export function SavedJobs() {
  const [page, setPage] = useState<Page>();
  const [busy, setBusy] = useState(true);
  const [error, setError] = useState("");

  function report(issue: unknown) {
    setError(issue instanceof Error ? issue.message : "Could not load saved jobs.");
  }

  useEffect(() => {
    const controller = new AbortController();
    void bookmarkRequest<Page>("list", {}, controller.signal)
      .then((value) => { if (!controller.signal.aborted) setPage(value); })
      .catch((issue) => { if (!controller.signal.aborted) report(issue); })
      .finally(() => { if (!controller.signal.aborted) setBusy(false); });
    return () => controller.abort();
  }, []);

  async function perform(operation: () => Promise<void>) {
    setBusy(true);
    setError("");
    try { await operation(); } catch (issue) { report(issue); } finally { setBusy(false); }
  }

  async function load(before?: string) {
    const next = await bookmarkRequest<Page>("list", { before });
    setPage((current) => before && current ? { ...next, items: [...current.items, ...next.items] } : next);
  }

  async function remove(id: string) {
    await bookmarkRequest("remove", { job_id: id });
    window.dispatchEvent(new CustomEvent(bookmarkChanged, { detail: { id, saved: false } }));
    if (page?.next_cursor === id) {
      setPage(undefined);
      await load();
    } else {
      setPage((current) => current && { ...current, items: current.items.filter(({ job }) => job.id !== id) });
    }
  }

  return <>
    {error && <div role="alert" className="content-state content-state-error">
      <p>{error}</p>
      <button type="button" className="secondary-link" disabled={busy} onClick={() => void perform(() => load())}>Reload saved jobs</button>
    </div>}
    {busy && <p role="status" className="content-state workspace-loading">Working on saved jobs…</p>}
    {page && !page.items.length && !page.next_cursor && <p className="content-state">No saved jobs yet. Save a job from your recommendations or Career Assistant.</p>}
    {!!page?.items.length && <ul className="detail-card workspace-records saved-records">
      {page.items.map(({ job, matched_skills, missing_skills }) => <li className="workspace-record" key={job.id}>
        <div className="record-identity">
          <span className="directory-icon"><Icon name="bookmark" /></span>
          <div><h2 className="record-title">{job.title}</h2><p className="muted-copy">{job.company}</p></div>
        </div>
        <p className="record-meta">{[job.is_synthetic && "Synthetic", !job.is_active && "Inactive", job.location,
          job.work_mode && displayCategory(job.work_mode), job.employment_type && displayCategory(job.employment_type)].filter(Boolean).join(" · ")}</p>
        <div className="record-actions">
          <TrackApplicationButton jobId={job.id} title={job.title} />
          <button type="button" className="button-tertiary" disabled={busy}
            aria-label={`Remove bookmark for ${job.title}`} onClick={() => void perform(() => remove(job.id))}>Remove bookmark</button>
        </div>
        <details className="evidence-details record-details"><summary>Job details</summary><p className="saved-job-description">{job.description}</p>
        {matched_skills !== null && <div className="skill-evidence">
          <section><h3>Matched required skills</h3><TagList items={matched_skills} empty="No required skills matched." tone="green" /></section>
          <section className="missing-skills"><h3>Required skills not listed</h3><TagList items={missing_skills ?? []} empty="None reported." /></section>
        </div>}</details>
      </li>)}
    </ul>}
    {page?.next_cursor && <div className="workspace-pager">
      <button type="button" className="secondary-link" disabled={busy}
        onClick={() => void perform(() => load(page.next_cursor ?? undefined))}>Load more saved jobs</button>
    </div>}
  </>;
}
