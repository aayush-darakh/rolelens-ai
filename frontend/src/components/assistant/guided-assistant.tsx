"use client";

import Link from "next/link";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { GuidedTurnView } from "@/components/assistant/guided-turn";
import { Icon } from "@/components/icon";
import { latestSelectableSearch, settleGuidedTurn, type GuidedReply, type GuidedTurn } from "@/lib/assistant-timeline";
import { requestCandidateProfile, requestRecommendations } from "@/lib/career-client";
import { parseSearchInput } from "@/lib/search-input";
import type { Recommendation } from "@/types/career";

export function GuidedAssistant() {
  const [query, setQuery] = useState("");
  const [issue, setIssue] = useState("");
  const [turns, setTurns] = useState<GuidedTurn[]>([]);
  const [focusTurn, setFocusTurn] = useState<number>();
  const [pending, setPending] = useState(false);
  const nextTurn = useRef(0);
  const inFlight = useRef(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const latestSearch = latestSelectableSearch(turns);

  useEffect(() => {
    if (focusTurn !== undefined) document.getElementById(`guided-turn-${focusTurn}`)?.focus();
  }, [focusTurn]);

  function append(action: string, reply: GuidedReply) {
    const id = ++nextTurn.current;
    setTurns((current) => [...current, { id, action, reply }]);
    return id;
  }

  async function run(action: string, message: string, fetchReply: () => Promise<Exclude<GuidedReply, { kind: "pending" }>>) {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    const id = append(action, { kind: "pending", message });
    try {
      const reply = await fetchReply();
      setTurns((current) => settleGuidedTurn(current, id, reply));
    } catch {
      setTurns((current) => settleGuidedTurn(current, id, { kind: "error", message: "The dashboard could not complete this action. Try again." }));
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const parsed = parseSearchInput({ query });
    if ("message" in parsed) {
      setIssue(parsed.message);
      input.current?.focus();
      return;
    }
    setIssue("");
    void run(parsed.input.query, "Searching the catalog using your saved profile…", async () => {
      const result = await requestRecommendations(parsed.input);
      return result.ok ? { kind: "search", results: result.data } : { kind: "error", message: result.error.message };
    });
  }

  function showProfile() {
    void run("Show My Profile", "Loading your saved profile…", async () => {
      const result = await requestCandidateProfile();
      return result.ok ? { kind: "profile", profile: result.data } : { kind: "error", message: result.error.message };
    });
  }

  function explain(job: Recommendation) {
    setFocusTurn(append(`Explain ${job.title} at ${job.company}`, { kind: "explanation", job }));
  }

  return (
    <div className="guided-layout">
      <aside className="guided-sidebar" aria-label="Assistant controls">
        <section className="detail-card guided-actions" aria-labelledby="guided-actions-title">
          <h2 id="guided-actions-title" className="section-title">Guided actions</h2>
          <button className="guided-action" type="button" onClick={() => input.current?.focus()}>
            <Icon name="briefcase" />Find Matching Jobs
          </button>
          <button className="guided-action" type="button" onClick={showProfile} disabled={pending}>
            <Icon name="person" />Show My Profile
          </button>
          <button className="guided-action" type="button" disabled={latestSearch === undefined}
            onClick={() => document.querySelector<HTMLButtonElement>(`#guided-turn-${latestSearch} [data-explain-action]`)?.focus()}>
            <Icon name="chart" />Explain a Recommendation
          </button>
          <Link className="guided-action" href="/profile?edit=1" prefetch={false}>
            <Icon name="overview" />Manage Preferences
          </Link>
        </section>
        <section className="detail-card guided-unavailable" aria-labelledby="conversation-mode-title">
          <h2 id="conversation-mode-title">AI Conversation Mode</h2>
          <p className="muted-copy">Live AI conversations will be available when an LLM provider is configured.</p>
        </section>
      </aside>

      <section className="guided-activity" aria-labelledby="guided-activity-title">
        <div className="detail-card guided-composer">
          <h2 id="guided-activity-title" className="section-title">Search for jobs</h2>
          <form noValidate onSubmit={search} className="search-form">
            <label htmlFor="guided-query">Job-search query</label>
            <textarea id="guided-query" ref={input} rows={2} value={query} required aria-invalid={Boolean(issue)}
              aria-describedby={issue ? "guided-query-error" : "guided-search-constraints"}
              onChange={(event) => { setQuery(event.target.value); setIssue(""); }}
              placeholder="Find Python backend internships" />
            {issue && <p id="guided-query-error" className="field-error" role="alert">{issue}</p>}
            <div className="guided-composer-footer">
              <p id="guided-search-constraints" className="muted-copy">Search uses your saved hard constraints.</p>
              <button className="primary-link search-submit" type="submit" disabled={pending}>Search jobs</button>
            </div>
          </form>
        </div>
        <section aria-labelledby="guided-timeline-title" className="guided-timeline">
          <div className="guided-timeline-head">
            <h2 id="guided-timeline-title" className="section-title">Guided activity</h2>
            <p className="muted-copy">Kept on this page while it is open.</p>
          </div>
          {turns.length ? (
            <ol>{turns.map((turn) => <GuidedTurnView key={turn.id} turn={turn} explain={explain} />)}</ol>
          ) : <p className="content-state">Search the catalog or choose Show My Profile to get started.</p>}
        </section>
      </section>
    </div>
  );
}
