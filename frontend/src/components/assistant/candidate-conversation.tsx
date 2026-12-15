"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { ConversationTurns, type Turn } from "@/components/assistant/conversation";
import type { Recommendation } from "@/types/career";

type Conversation = { id: string; title: string };
type ConversationPage = { conversations: Conversation[]; next_cursor: string | null };
type HistoryPage = { messages: Turn[]; next_offset: number | null };
type Reply = { conversation_id: string; assistant_response: string; recommendations: Recommendation[] };
type Action = "list" | "history" | "chat" | "rename" | "delete";

async function requestAssistant<T>(action: Action, input: object = {}, signal?: AbortSignal): Promise<T> {
  const response = await fetch("/api/candidate/assistant", {
    method: "POST", headers: { "Content-Type": "application/json" }, signal, cache: "no-store",
    body: JSON.stringify({ action, ...input }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(typeof payload.error === "string" ? payload.error : "The assistant could not complete this request.");
  return payload as T;
}

export function CandidateConversation() {
  const [list, setList] = useState<ConversationPage>({ conversations: [], next_cursor: null });
  const [listLoading, setListLoading] = useState(true);
  const [selected, setSelected] = useState<Conversation | null>(null);
  const [history, setHistory] = useState<HistoryPage>({ messages: [], next_offset: null });
  const [message, setMessage] = useState("");
  const [title, setTitle] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [historyExpanded, setHistoryExpanded] = useState(false);
  const historyId = useId();
  const running = useRef(false);

  useEffect(() => {
    const controller = new AbortController();
    void requestAssistant<ConversationPage>("list", {}, controller.signal)
      .then((page) => { if (!controller.signal.aborted) setList(page); })
      .catch(() => { if (!controller.signal.aborted) setError("Saved conversations could not be loaded."); })
      .finally(() => { if (!controller.signal.aborted) setListLoading(false); });
    return () => controller.abort();
  }, []);

  async function perform(work: () => Promise<void>) {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (error) {
      setError(error instanceof Error ? error.message : "The assistant is unavailable. Try Guided Mode.");
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  function startNew() {
    setSelected(null);
    setHistory({ messages: [], next_offset: null });
    setTitle(null);
    setMessage("");
    setError("");
  }

  function open(conversation: Conversation) {
    void perform(async () => {
      const page = await requestAssistant<HistoryPage>("history", { conversation_id: conversation.id });
      setSelected(conversation);
      setHistory(page);
      setTitle(null);
      setMessage("");
    });
  }

  function send(question: string) {
    if (!question) return;
    void perform(async () => {
      const reply = await requestAssistant<Reply>("chat", { conversation_id: selected?.id, message: question });
      setHistory((previous) => ({
        next_offset: previous.next_offset === null ? null : previous.next_offset + 2,
        messages: [...previous.messages, { role: "user", content: question },
          { role: "assistant", content: reply.assistant_response, jobs: reply.recommendations }],
      }));
      setMessage("");
      if (!selected) {
        const created = { id: reply.conversation_id, title: "New conversation" };
        setSelected(created);
        setList((previous) => ({ ...previous, conversations: [created, ...previous.conversations.filter((row) => row.id !== created.id)] }));
      }
    });
  }

  function rename(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !title?.trim()) return;
    void perform(async () => {
      const renamed = await requestAssistant<Conversation>("rename", { conversation_id: selected.id, title: title.trim() });
      setSelected(renamed);
      setList((previous) => ({ ...previous, conversations: previous.conversations.map((row) => row.id === renamed.id ? renamed : row) }));
      setTitle(null);
    });
  }

  function remove() {
    if (!selected || !window.confirm("Delete this conversation and its message history?")) return;
    void perform(async () => {
      await requestAssistant("delete", { conversation_id: selected.id });
      startNew();
      setList(await requestAssistant<ConversationPage>("list"));
    });
  }

  return <div id="ai-conversation" className="candidate-conversations conversation-workspace">
    <aside className="detail-card conversation-history" aria-labelledby="saved-conversations" data-expanded={historyExpanded}>
      <div className="history-toolbar">
        <h2 id="saved-conversations" className="section-title">Conversations</h2>
        <button className="secondary-link conversation-history-toggle" type="button" aria-controls={historyId}
          aria-expanded={historyExpanded} onClick={() => setHistoryExpanded((expanded) => !expanded)}>History</button>
        <button className="button-tertiary" type="button" onClick={startNew} disabled={busy}>New conversation</button>
      </div>
      <div id={historyId} className="conversation-history-content">
        {listLoading ? <p className="muted-copy" role="status">Loading conversations…</p>
          : !list.conversations.length && <p className="muted-copy">No saved conversations yet.</p>}
        <ul className="conversation-list">
          {list.conversations.map((conversation) =>
            <li key={conversation.id}>
              <button type="button" className="button-tertiary guided-action" aria-pressed={selected?.id === conversation.id}
                disabled={busy} onClick={() => open(conversation)}>{conversation.title}</button>
            </li>)}
        </ul>
        {list.next_cursor && <button className="secondary-link" type="button" disabled={busy}
          onClick={() => void perform(async () => {
            const page = await requestAssistant<ConversationPage>("list", { before: list.next_cursor });
            setList({ conversations: [...list.conversations, ...page.conversations], next_cursor: page.next_cursor });
          })}>Load more conversations</button>}
      </div>
    </aside>

    <section className="detail-card guided-composer conversation-panel" aria-labelledby="candidate-conversation-title">
      <h2 id="candidate-conversation-title" className="section-title">AI Conversation Mode</h2>
      <p className="conversation-disclosure muted-copy">AI Conversation Mode may send relevant messages and profile context to Groq. Guided Mode uses database search and ranking.</p>
      {selected && <div className="guided-composer-footer">
        <p>{selected.title}</p>
        <div className="profile-actions">
          <button type="button" className="secondary-link" disabled={busy} onClick={() => setTitle(selected.title)}>Rename</button>
          <button type="button" className="button-danger" disabled={busy} onClick={remove}>Delete</button>
        </div>
      </div>}
      {title !== null && <form className="search-form" onSubmit={rename}>
        <label htmlFor="conversation-title">Conversation title</label>
        <input id="conversation-title" value={title} maxLength={80} required onChange={(event) => setTitle(event.target.value)} />
        <div className="guided-composer-footer">
          <button type="submit" className="primary-link" disabled={busy}>Save title</button>
          <button type="button" className="secondary-link" disabled={busy} onClick={() => setTitle(null)}>Cancel</button>
        </div>
      </form>}
      {selected && history.next_offset !== null && <button className="secondary-link" type="button" disabled={busy}
        onClick={() => void perform(async () => {
          const page = await requestAssistant<HistoryPage>("history", { conversation_id: selected.id, offset: history.next_offset });
          setHistory({ messages: [...page.messages, ...history.messages], next_offset: page.next_offset });
        })}>Load earlier messages</button>}
      <ConversationTurns turns={history.messages} personal explain={(job) => send(`Explain why job ${job.job_id} matches my profile.`)} />
      <form className="search-form material-frosted conversation-composer" onSubmit={(event) => { event.preventDefault(); send(message.trim()); }}>
        <label htmlFor="candidate-assistant-message">Message</label>
        <textarea id="candidate-assistant-message" rows={2} value={message} maxLength={500} required
          onChange={(event) => setMessage(event.target.value)} placeholder="Find remote Python internships" />
        {error && <p role="alert" className="field-error">{error} <a href="#candidate-guided">Go to Guided Mode</a></p>}
        <div className="guided-composer-footer">
          <button className="primary-link search-submit" type="submit" disabled={busy || listLoading}>Send</button>
          {busy && <p role="status">Working…</p>}
        </div>
      </form>
    </section>
  </div>;
}
