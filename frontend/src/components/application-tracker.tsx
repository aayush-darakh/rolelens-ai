"use client";

import { useEffect, useState, type FormEvent } from "react";
import { applicationRequest, statuses, type Application, type Status } from "@/lib/applications";

type Page = { items: Application[]; total: number; page_size: number };
type Stats = Partial<Record<Status, number>>;

function statusLabel(status: Status) {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function StatusOptions() {
  return statuses.map((status) => <option key={status} value={status}>{statusLabel(status)}</option>);
}

function ApplicationForm({ entry, busy, cancel, save }: {
  entry: Application | null;
  busy: boolean;
  cancel: () => void;
  save: (fields: object) => void;
}) {
  const dateFields = [
    ["applied_on", "Date applied"],
    ["deadline", "Application deadline"],
    ["next_event_on", "Next assessment or interview"],
  ] as const;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const fields = Object.fromEntries(Array.from(form, ([key, value]) => [key, String(value).trim() || null]));
    save(fields);
  }

  return <form className="detail-card profile-editor workspace-editor" onSubmit={submit}>
    <h2 className="section-title">{entry ? "Edit application" : "Add external opportunity"}</h2>
    <fieldset className="profile-editor-fields" disabled={busy}>
      <div className="profile-field-grid">
        <label className="profile-field">Company<input name="company" required maxLength={250} defaultValue={entry?.company} /></label>
        <label className="profile-field">Job title<input name="title" required maxLength={250} defaultValue={entry?.title} /></label>
        <label className="profile-field">Application URL<input name="external_url" type="url" maxLength={2048} defaultValue={entry?.external_url ?? ""} /></label>
        <label className="profile-field">Status<select name="status" defaultValue={entry?.status ?? "planned"}><StatusOptions /></select></label>
        {dateFields.map(([name, label]) => <label key={name} className="profile-field">{label}
          <input name={name} type="date" defaultValue={entry?.[name] ?? ""} />
        </label>)}
      </div>
      <label className="profile-field">Personal notes<textarea name="notes" rows={4} maxLength={4000} defaultValue={entry?.notes ?? ""} /></label>
      <div className="profile-actions">
        <button className="primary-link" type="submit">{busy ? "Saving…" : "Save application"}</button>
        <button className="secondary-link" type="button" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

function safeLink(value: string | null) {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (["http:", "https:"].includes(url.protocol) && !url.username && !url.password) return url.href;
  } catch { /* Invalid stored URLs have no link. */ }
  return null;
}

export function ApplicationTracker() {
  const [data, setData] = useState<Page>();
  const [stats, setStats] = useState<Stats>({});
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [filter, setFilter] = useState<Status | "">("");
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editor, setEditor] = useState<Application | null>();

  useEffect(() => {
    const controller = new AbortController();
    void Promise.all([
      applicationRequest<Page>("list", { page, search, status: filter || null }, controller.signal),
      applicationRequest<Stats>("stats", {}, controller.signal),
    ]).then(([results, counts]) => {
      if (controller.signal.aborted) return;
      setData(results);
      setStats(counts);
      if (page > 1 && !results.items.length) {
        setPage(Math.max(1, Math.ceil(results.total / results.page_size)));
        return;
      }
      setLoading(false);
    }).catch((issue: unknown) => {
      if (controller.signal.aborted) return;
      setError(issue instanceof Error ? issue.message : "Could not load applications.");
      setLoading(false);
    });
    return () => controller.abort();
  }, [page, search, filter, revision]);

  function refresh() {
    setLoading(true);
    setError("");
    setRevision((value) => value + 1);
  }

  async function change(action: "create" | "edit" | "delete", fields: object, done?: () => void) {
    setBusy(true);
    setError("");
    try {
      await applicationRequest(action, fields);
      done?.();
      refresh();
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Could not update the application.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="tracker operations-workspace">
    <section className="detail-card workspace-summary" aria-labelledby="application-summary">
      <h2 className="section-title" id="application-summary">Summary</h2>
      <dl className="tracker-stats metric-strip">
        <div><dt>Total</dt><dd>{data ? Object.values(stats).reduce((sum, value) => sum + value, 0) : "—"}</dd></div>
        {statuses.map((status) => <div key={status}><dt>{statusLabel(status)}</dt><dd>{data ? stats[status] ?? 0 : "—"}</dd></div>)}
      </dl>
    </section>
    <form className="detail-card search-form workspace-filters" onSubmit={(event) => {
      event.preventDefault();
      if (page !== 1 || query.trim() !== search) {
        setPage(1);
        setSearch(query.trim());
      }
      refresh();
    }}>
      <div className="tracker-filters">
        <label>Search by company or title<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} maxLength={160} /></label>
        <label>Filter by status<select value={filter} onChange={(event) => {
          setFilter(event.target.value as Status | "");
          setPage(1);
          refresh();
        }}><option value="">All statuses</option><StatusOptions /></select></label>
        <button type="submit" className="secondary-link" disabled={loading || busy}>Search applications</button>
        <button type="button" className="primary-link" disabled={busy} onClick={() => setEditor(null)}>Add application</button>
      </div>
    </form>
    {error && <div className="content-state content-state-error" role="alert">
      <p>{error}</p><button className="secondary-link" type="button" onClick={refresh} disabled={loading || busy}>Reload applications</button>
    </div>}
    {editor !== undefined && <ApplicationForm key={editor?.id ?? "external"} entry={editor} busy={busy}
      cancel={() => setEditor(undefined)} save={(fields) => void change(
        editor ? "edit" : "create", editor ? { id: editor.id, ...fields } : fields,
        () => { setEditor(undefined); if (!editor) setPage(1); },
      )} />}
    {loading && <p className="content-state workspace-loading" role="status">Loading applications…</p>}
    {!loading && data?.items.length === 0 && <p className="content-state">
      {search || filter ? "No applications match these filters." : "No applications yet. Add an external opportunity or track a catalog job."}
    </p>}
    {!!data?.items.length && <div className="detail-card workspace-records application-records">
      {data.items.map((entry) => {
        const url = safeLink(entry.external_url);
        return <article className="workspace-record application-record" key={entry.id}>
          <div>
            <h2 className="record-title">{entry.title}</h2>
            <p className="muted-copy">{entry.company}</p>
            <p className="record-meta">{entry.job_id ? entry.is_synthetic ? "Synthetic catalog job" : "Catalog job" : "External opportunity"}</p>
          </div>
          <label className="profile-field application-status">Status<select data-status={entry.status} aria-label={`Status for ${entry.title}`} value={entry.status} disabled={busy || loading}
            onChange={(event) => void change("edit", { id: entry.id, status: event.target.value })}><StatusOptions /></select></label>
          <dl className="tracker-stats record-dates">
            <div><dt>Applied</dt><dd>{entry.applied_on ? <time dateTime={entry.applied_on}>{entry.applied_on}</time> : "—"}</dd></div>
            <div><dt>Deadline</dt><dd>{entry.deadline ? <time dateTime={entry.deadline}>{entry.deadline}</time> : "—"}</dd></div>
            <div><dt>Next assessment or interview</dt><dd>{entry.next_event_on ? <time dateTime={entry.next_event_on}>{entry.next_event_on}</time> : "—"}</dd></div>
          </dl>
          <div className="profile-actions record-actions">
            {url && <a className="button-tertiary" href={url} target="_blank" rel="noopener noreferrer">Open application website</a>}
            <button type="button" className="secondary-link" disabled={busy || loading} onClick={() => setEditor(entry)}>Edit</button>
            <button type="button" className="button-danger" disabled={busy || loading} onClick={() => {
              if (window.confirm(`Delete the application for ${entry.title}?`)) void change("delete", { id: entry.id },
                () => { if (editor?.id === entry.id) setEditor(undefined); });
            }}>Delete</button>
          </div>
          {entry.notes && <details className="evidence-details record-details"><summary>Personal notes</summary><p className="saved-job-description">{entry.notes}</p></details>}
        </article>;
      })}
    </div>}
    {data && (data.total > data.page_size || page > 1) && <nav className="profile-actions workspace-pager" aria-label="Application pages">
      <button className="secondary-link" type="button" disabled={page === 1 || loading || busy}
        onClick={() => { setPage((value) => value - 1); refresh(); }}>Previous</button>
      <span>Page {page}</span>
      <button className="secondary-link" type="button" disabled={page * data.page_size >= data.total || loading || busy}
        onClick={() => { setPage((value) => value + 1); refresh(); }}>Next</button>
    </nav>}
  </div>;
}
