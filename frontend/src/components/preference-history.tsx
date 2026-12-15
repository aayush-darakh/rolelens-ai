"use client";

import { useEffect, useState } from "react";
import { TagList } from "@/components/tag-list";
import { displayCategory } from "@/lib/display";
import { profileFields } from "@/lib/profile-edit";
import { requestProfile } from "@/lib/profile-request";
import type { CareerResult } from "@/types/career";
import type { PreferenceHistoryEntry } from "@/types/profile";

const timeFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function PreferenceHistory({ revision, personal = false }: { revision: number; personal?: boolean }) {
  const [loaded, setLoaded] = useState<{ revision: number; result: CareerResult<PreferenceHistoryEntry[]> }>();
  useEffect(() => {
    const controller = new AbortController();
    void requestProfile<PreferenceHistoryEntry[]>(personal ? "/api/candidate/history" : "/api/profile/history", { signal: controller.signal }).then((result) => {
      if (!controller.signal.aborted) setLoaded({ revision, result });
    });
    return () => controller.abort();
  }, [personal, revision]);

  const result = loaded?.revision === revision ? loaded.result : undefined;
  return (
    <section id={personal ? "preference-history" : undefined} className="detail-card preference-history settings-group" aria-labelledby="history-title">
      <h2 id="history-title" className="section-title">Preference History</h2>
      {!result ? <p className="muted-copy" role="status">Loading preference history…</p>
        : !result.ok ? <p className="muted-copy" role="alert">{result.error.message}</p>
        : !result.data.length ? <p className="muted-copy">No preference changes recorded yet.</p>
        : <ol className="history-list">
          {result.data.map((entry, index) => {
            const field = profileFields[entry.field];
            const values = (items: string[]) => "options" in field ? items.map(displayCategory) : items;
            return (
              <li className="history-entry" key={`${entry.changed_at}:${entry.field}:${index}`}>
                <div className="history-entry-header">
                  <h3>{field.label}</h3>
                  <time dateTime={entry.changed_at}>{timeFormat.format(new Date(entry.changed_at))}</time>
                </div>
                <dl className="history-values">
                  <div><dt>Previous</dt><dd><TagList items={values(entry.previous)} empty="None set." /></dd></div>
                  <div><dt>New</dt><dd><TagList items={values(entry.current)} empty="None set." tone="blue" /></dd></div>
                </dl>
              </li>
            );
          })}
        </ol>}
    </section>
  );
}
