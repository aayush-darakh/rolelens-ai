"use client";

import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { adminRequest, type AdminAction } from "@/lib/admin";
import { displayCategory } from "@/lib/display";
import { employmentTypes, workModes } from "@/lib/profile-edit";

type Counts = Record<"accounts" | "active_candidates" | "disabled_candidates" | "jobs" | "active_jobs"
  | "inactive_jobs" | "saved_jobs" | "applications", number>;
type Overview = { counts: Counts; ai: Record<string, number>; backend: string; database: string; pgvector: string };
type Candidate = { id: string; status: "active" | "disabled"; created_at: string };
type Audit = { id: string; actor_account_id: string | null; target_account_id: string | null; job_id: string | null;
  action: string; created_at: string };
type Job = {
  id: string; source: string; source_job_id: string; title: string; company: string; description: string;
  location: string | null; work_mode: string | null; employment_type: string | null;
  required_skills: string[]; preferred_skills: string[]; is_active: boolean; is_synthetic: boolean;
};
type Page<T> = { items: T[]; has_more: boolean };
type JobPage = { items: Job[]; total: number; page_size: number };

function useAdminData<T>(action: AdminAction, input: object) {
  const body = JSON.stringify(input);
  const [revision, setRevision] = useState(0);
  const key = `${revision}:${body}`;
  const [result, setResult] = useState<{ key: string; data?: T; error?: string }>();
  useEffect(() => {
    const controller = new AbortController();
    void adminRequest<T>(action, JSON.parse(body), controller.signal)
      .then((data) => { if (!controller.signal.aborted) setResult({ key, data }); })
      .catch((issue: Error) => { if (!controller.signal.aborted) setResult({ key, error: issue.message }); });
    return () => controller.abort();
  }, [action, key, body]);
  return { data: result?.key === key ? result.data : undefined, error: result?.key === key ? result.error : undefined,
    reload: () => setRevision((value) => value + 1) };
}

function ResultState({ error, retry, children }: { error?: string; retry: () => void; children?: ReactNode }) {
  if (error) return <div className="content-state content-state-error" role="alert">
    <p>{error}</p><button className="secondary-link" type="button" onClick={retry}>Retry</button>
  </div>;
  return children ?? <p role="status">Loading administrator data…</p>;
}

function Pager({ page, more, setPage }: { page: number; more: boolean; setPage: (page: number) => void }) {
  if (page === 1 && !more) return null;
  return <nav className="profile-actions" aria-label="Pages">
    <button type="button" className="secondary-link" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
    <span>Page {page}</span>
    <button type="button" className="secondary-link" disabled={!more || page >= 10000} onClick={() => setPage(page + 1)}>Next</button>
  </nav>;
}

const countLabels: Record<keyof Counts, string> = {
  accounts: "Registered accounts", active_candidates: "Active candidates", disabled_candidates: "Disabled candidates",
  jobs: "Catalog jobs", active_jobs: "Active jobs", inactive_jobs: "Inactive jobs",
  saved_jobs: "Saved jobs", applications: "Tracked applications",
};

function AdminOverview() {
  const result = useAdminData<Overview>("overview", {});
  const data = result.data;
  const ai = data?.ai;
  return <div className="tracker">
    <h2 className="section-title">Admin Overview</h2>
    <dl className="admin-metrics">
      {(Object.keys(countLabels) as (keyof Counts)[]).map((key) => <div className="detail-card" key={key}>
        <dt>{countLabels[key]}</dt><dd>{data?.counts[key]?.toLocaleString() ?? "Unavailable"}</dd>
      </div>)}
    </dl>
    <div className="recommendation-grid">
      <section className="detail-card">
        <h3 className="section-title">AI usage</h3>
        <p className="muted-copy">Accepted turns in this backend process. Counters reset on restart.</p>
        <dl className="tracker-stats">
          <div><dt>Last minute</dt><dd>{ai ? `${ai.last_minute} / ${ai.shared_minute}` : "Unavailable"}</dd></div>
          <div><dt>Last 24 hours</dt><dd>{ai ? `${ai.last_day} / ${ai.shared_day}` : "Unavailable"}</dd></div>
          <div><dt>Per candidate</dt><dd>{ai ? `${ai.candidate_minute}/min · ${ai.candidate_day}/day` : "Unavailable"}</dd></div>
          <div><dt>Concurrent inference limit</dt><dd>{ai?.max_concurrent ?? "Unavailable"}</dd></div>
        </dl>
      </section>
      <section className="detail-card">
        <h3 className="section-title">System health</h3>
        <dl className="tracker-stats">
          <div><dt>Backend</dt><dd>{data?.backend ?? "Unavailable"}</dd></div>
          <div><dt>Database</dt><dd>{data?.database ?? "Unavailable"}</dd></div>
          <div><dt>pgvector</dt><dd>{data?.pgvector ?? "Unavailable"}</dd></div>
        </dl>
      </section>
    </div>
    {!data && <ResultState error={result.error} retry={result.reload} />}
    {data && <button className="secondary-link" type="button" onClick={result.reload}>Refresh overview</button>}
  </div>;
}

function Accounts() {
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState({ search: "", status: "" });
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const result = useAdminData<Page<Candidate>>("accounts", { ...filter, status: filter.status || null, page });

  async function toggle(account: Candidate) {
    const enable = account.status === "disabled";
    if (!window.confirm(`${enable ? "Reactivate" : "Disable"} candidate ${account.id}?`)) return;
    setBusy(true);
    setNotice("");
    setError("");
    try {
      await adminRequest("account-status", { id: account.id, status: enable ? "active" : "disabled" });
      setNotice(enable ? "Candidate reactivated." : "Candidate disabled and sessions revoked.");
      result.reload();
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Account status could not be changed.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="tracker">
    <h2 className="section-title">User Management</h2>
    <form className="detail-card tracker-filters" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      setFilter({ search: String(form.get("search")).trim(), status: String(form.get("status")) });
      setPage(1);
    }}>
      <label>Candidate UUID<input type="search" name="search" maxLength={36} pattern="[a-fA-F0-9\\-]*" /></label>
      <label>Account status<select name="status"><option value="">All statuses</option><option value="active">Active</option><option value="disabled">Disabled</option></select></label>
      <button type="submit" className="secondary-link">Search candidates</button>
    </form>
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert" className="field-error">{error}</p>}
    <ResultState error={result.error} retry={result.reload}>{result.data && <>
      {!result.data.items.length && <p className="content-state">No candidates match these filters.</p>}
      {result.data.items.map((account) => <article className="detail-card admin-row" key={account.id}>
        <div><strong>{account.id}</strong><p>Registered <time dateTime={account.created_at}>{new Date(account.created_at).toLocaleDateString()}</time></p></div>
        <span>{account.status === "active" ? "Active" : "Disabled"}</span>
        <button type="button" className="secondary-link" disabled={busy}
          onClick={() => void toggle(account)}>{account.status === "active" ? "Disable" : "Reactivate"}</button>
      </article>)}
      <Pager page={page} more={result.data.has_more} setPage={setPage} />
    </>}</ResultState>
  </div>;
}

function JobForm({ job, busy, cancel, save }: { job: Job | null; busy: boolean; cancel: () => void; save: (fields: object) => void }) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const get = (key: string) => String(form.get(key) ?? "").trim();
    const skills = (key: string) => get(key).split(",").map((skill) => skill.trim()).filter(Boolean);
    save({
      title: get("title"), company: get("company"), source: get("source"), source_job_id: get("source_job_id"),
      description: get("description"), location: get("location") || null, work_mode: get("work_mode") || null,
      employment_type: get("employment_type") || null, required_skills: skills("required_skills"),
      preferred_skills: skills("preferred_skills"), is_active: form.has("is_active"),
    });
  }
  const fields = [["title", "Job title"], ["company", "Company"], ["source", "Source"],
    ["source_job_id", "Source job ID"], ["location", "Location"]] as const;
  return <form className="detail-card profile-editor" onSubmit={submit}>
    <h3 className="section-title">{job ? "Edit job" : "Add job"}</h3>
    <fieldset className="profile-editor-fields" disabled={busy}>
      <div className="profile-field-grid">
        {fields.map(([key, label]) => <label className="profile-field" key={key}>{label}
          <input name={key} maxLength={250} required={key !== "location"}
            defaultValue={job?.[key] ?? (key === "source" ? "rolelens-synthetic" : "")} />
        </label>)}
        <label className="profile-field">Work mode<select name="work_mode" defaultValue={job?.work_mode ?? ""}>
          <option value="">Unspecified</option>{workModes.map((mode) => <option value={mode} key={mode}>{displayCategory(mode)}</option>)}
        </select></label>
        <label className="profile-field">Employment type<select name="employment_type" defaultValue={job?.employment_type ?? ""}>
          <option value="">Unspecified</option>{employmentTypes.map((type) => <option value={type} key={type}>{displayCategory(type)}</option>)}
        </select></label>
      </div>
      <p className="muted-copy">Use the source <code>rolelens-synthetic</code> for fictional listings.</p>
      <label className="profile-field">Description<textarea name="description" required maxLength={10000} rows={4} defaultValue={job?.description} /></label>
      <label className="profile-field">Required skills, comma-separated<textarea name="required_skills" rows={2} maxLength={8100} defaultValue={job?.required_skills.join(", ")} /></label>
      <label className="profile-field">Preferred skills, comma-separated<textarea name="preferred_skills" rows={2} maxLength={8100} defaultValue={job?.preferred_skills.join(", ")} /></label>
      <label className="admin-checkbox"><input name="is_active" type="checkbox" defaultChecked={job?.is_active ?? true} />Active listing</label>
      <div className="profile-actions">
        <button type="submit" className="primary-link">{busy ? "Saving…" : "Save job"}</button>
        <button type="button" className="secondary-link" onClick={cancel}>Cancel</button>
      </div>
    </fieldset>
  </form>;
}

function Catalog() {
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState({ search: "", active: "", synthetic: "" });
  const [editor, setEditor] = useState<Job | null>();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const result = useAdminData<JobPage>("jobs", {
    search: filter.search, page, active: filter.active ? filter.active === "true" : null,
    synthetic: filter.synthetic ? filter.synthetic === "true" : null,
  });

  async function change(action: "job-create" | "job-edit" | "job-status" | "job-embed", fields: object, message: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await adminRequest(action, fields);
      if (action === "job-create" || action === "job-edit") setEditor(undefined);
      if (action === "job-create") setPage(1);
      setNotice(message);
      result.reload();
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Catalog update failed.");
    } finally {
      setBusy(false);
    }
  }

  return <div className="tracker">
    <h2 className="section-title">Job Management</h2>
    <form className="detail-card tracker-filters" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      setFilter({ search: String(form.get("search")).trim(), active: String(form.get("active")), synthetic: String(form.get("synthetic")) });
      setPage(1);
    }}>
      <label>Search title, company or source<input name="search" type="search" maxLength={160} /></label>
      <label>Listing status<select name="active"><option value="">All statuses</option><option value="true">Active</option><option value="false">Inactive</option></select></label>
      <label>Listing type<select name="synthetic"><option value="">All types</option><option value="true">Synthetic</option><option value="false">Genuine</option></select></label>
      <button type="submit" className="secondary-link">Search jobs</button>
      <button type="button" className="primary-link" disabled={busy} onClick={() => setEditor(null)}>Add job</button>
    </form>
    {notice && <p role="status">{notice}</p>}
    {error && <p role="alert" className="field-error">{error}</p>}
    {editor !== undefined && <JobForm key={editor?.id ?? "new"} job={editor} busy={busy} cancel={() => setEditor(undefined)}
      save={(fields) => void change(editor ? "job-edit" : "job-create", editor ? { ...fields, id: editor.id } : fields, "Job saved.")} />}
    <ResultState error={result.error} retry={result.reload}>{result.data && <>
      {!result.data.items.length && <p className="content-state">No jobs match these filters.</p>}
      {result.data.items.map((job) => <article className="detail-card admin-row" key={job.id}>
        <div>
          <h3 className="section-title">{job.title}</h3><p>{job.company}</p>
          <p className="muted-copy">{job.is_synthetic ? "Synthetic" : "Genuine"} · {job.source} · {job.source_job_id}</p>
        </div>
        <span>{job.is_active ? "Active" : "Inactive"}</span>
        <div className="profile-actions">
          <button type="button" className="secondary-link" disabled={busy} onClick={() => setEditor(job)}>Edit</button>
          <button type="button" className="secondary-link" disabled={busy} onClick={() => {
            const activate = !job.is_active;
            if (window.confirm(`${activate ? "Activate" : "Deactivate"} ${job.title}?`)) {
              void change("job-status", { id: job.id, is_active: activate }, activate ? "Job activated." : "Job deactivated.");
            }
          }}>{job.is_active ? "Deactivate" : "Activate"}</button>
          <button type="button" className="secondary-link" disabled={busy}
            onClick={() => void change("job-embed", { id: job.id }, "Embedding generated.")}>Generate embedding</button>
        </div>
      </article>)}
      <Pager page={page} more={page * result.data.page_size < result.data.total} setPage={setPage} />
    </>}</ResultState>
  </div>;
}

const auditLabels: Record<string, string> = {
  "account.promote_admin": "Administrator provisioned", "account.disable": "Candidate disabled",
  "account.reactivate": "Candidate reactivated", "job.create": "Job created", "job.edit": "Job edited",
  "job.activate": "Job activated", "job.deactivate": "Job deactivated", "job.embed": "Embedding generated",
};

function AuditHistory() {
  const [page, setPage] = useState(1);
  const result = useAdminData<Page<Audit>>("audit", { page });
  return <div className="tracker">
    <h2 className="section-title">Audit History</h2>
    <ResultState error={result.error} retry={result.reload}>{result.data && <>
      {!result.data.items.length && <p className="content-state">No audit events yet.</p>}
      {result.data.items.map((event) => <article className="detail-card admin-row" key={event.id}>
        <div><strong>{auditLabels[event.action] ?? event.action}</strong>
          <p>Actor {event.actor_account_id ?? "Database operator"}</p>
          <p>Target {event.target_account_id ?? event.job_id ?? "Unavailable"}</p></div>
        <time dateTime={event.created_at}>{new Date(event.created_at).toLocaleString()}</time>
      </article>)}
      <Pager page={page} more={result.data.has_more} setPage={setPage} />
    </>}</ResultState>
  </div>;
}

const panels = { Overview: AdminOverview, Users: Accounts, Jobs: Catalog, Audit: AuditHistory };

export function AdminDashboard() {
  const [panel, setPanel] = useState<keyof typeof panels>("Overview");
  const Panel = panels[panel];
  return <div className="tracker">
    <nav className="admin-navigation profile-actions" aria-label="Administration">
      {(Object.keys(panels) as (keyof typeof panels)[]).map((name) => <button key={name} type="button"
        className="button-tertiary" aria-pressed={panel === name} onClick={() => setPanel(name)}>{name}</button>)}
    </nav>
    <Panel />
  </div>;
}
