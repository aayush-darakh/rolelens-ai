"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { RecommendationCard } from "@/components/recommendation-card";
import type { Recommendation } from "@/types/career";

export type Turn = { role: "user" | "assistant"; content: string; jobs?: Recommendation[] };
const storageKey = "rolelens-local-conversation";

export function ConversationTurns({ turns, explain, personal = false }: {
  turns: Turn[]; explain: (job: Recommendation) => void; personal?: boolean;
}) {
  return <ol className="conversation-turns" aria-live="polite">
    {turns.map((turn, index) => <li key={index} data-speaker={turn.role}>
      <div className="message-bubble">
        <strong>{turn.role === "user" ? "You" : "RoleLens"}</strong>
        <p>{turn.content}</p>
      </div>
      {!!turn.jobs?.length && <div className="message-jobs">
        {turn.jobs.map((job) => <RecommendationCard key={job.job_id} job={job} personal={personal} onExplain={() => explain(job)} />)}
      </div>}
    </li>)}
  </ol>;
}

export function Conversation({ readOnly }: { readOnly: boolean }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const thread = useRef<string>(null);
  const running = useRef(false);

  useEffect(() => {
    if (readOnly) return;
    const stored = sessionStorage.getItem(storageKey);
    if (!stored) return;
    const controller = new AbortController();
    const restore = async () => {
      const response = await fetch(`/api/assistant?conversation_id=${encodeURIComponent(stored)}`, { signal: controller.signal });
      if (!response.ok) return;
      const data = await response.json();
      if (!controller.signal.aborted && !running.current && thread.current === null) {
        thread.current = stored;
        setTurns(data.messages);
      }
    };
    void restore().catch(() => {});
    return () => controller.abort();
  }, [readOnly]);

  async function send(input: string) {
    if (!input.trim() || running.current) return;
    running.current = true;
    setBusy(true);
    setError("");
    setTurns((current) => [...current, { role: "user", content: input }]);
    try {
      const response = await fetch("/api/assistant", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: input, conversation_id: readOnly ? undefined : thread.current ?? undefined }) });
      const reply = await response.json();
      if (!response.ok) {
        setError(reply.error ?? "The assistant is unavailable. Try Guided Mode.");
        return;
      }
      if (!readOnly && typeof reply.conversation_id === "string") {
        thread.current = reply.conversation_id;
        sessionStorage.setItem(storageKey, reply.conversation_id);
      }
      setTurns((current) => [...current, { role: "assistant", content: reply.assistant_response, jobs: reply.recommendations }]);
    } catch {
      setError("The assistant is unavailable. Try Guided Mode.");
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void send(message.trim());
    setMessage("");
  }

  return <section id="ai-conversation" className="detail-card guided-composer conversation-panel" aria-labelledby="conversation-mode-title">
    <h2 id="conversation-mode-title">AI Conversation Mode</h2>
    <p className="conversation-disclosure muted-copy">{readOnly
      ? "Search synthetic jobs, view the fictional profile or explain a recommendation. Messages are processed by Groq and are kept on this page only."
      : "AI Conversation Mode sends your message and relevant context to Groq. Guided Mode uses database search and ranking."}</p>
    <ConversationTurns turns={turns} explain={(job) => void send(`Explain why job ${job.job_id} matches the profile.`)} />
    <form className="search-form material-frosted conversation-composer" onSubmit={submit}>
      <label htmlFor="conversation-message">Message</label>
      <textarea id="conversation-message" rows={2} value={message} maxLength={readOnly ? 500 : 2000} required
        onChange={(event) => setMessage(event.target.value)} placeholder="Find Python backend internships" />
      {error && <p className="field-error" role="alert">{error}</p>}
      <div className="guided-composer-footer">
        <button className="primary-link search-submit" type="submit" disabled={busy}>{busy ? "Working…" : "Send"}</button>
        <button className="button-tertiary" type="button" disabled={busy} onClick={() => {
          thread.current = null;
          if (!readOnly) sessionStorage.removeItem(storageKey);
          setTurns([]);
          setError("");
        }}>New conversation</button>
        {busy && <p role="status">Waiting for a reply…</p>}
      </div>
    </form>
  </section>;
}
