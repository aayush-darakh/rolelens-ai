"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import type { PersonalDetails } from "@/lib/account-settings";

const dateLabel = new Intl.DateTimeFormat("en", { dateStyle: "long", timeZone: "UTC" });

export function PersonalDetailsForm({ details, today }: { details: PersonalDetails; today: string }) {
  const router = useRouter();
  const [editing, setEditing] = useState(false);
  const [pending, setPending] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");
  const firstName = useRef<HTMLInputElement>(null);
  const editAction = useRef<HTMLButtonElement>(null);
  const restoreFocus = useRef(false);

  useEffect(() => {
    if (editing) firstName.current?.focus();
    else if (restoreFocus.current) {
      editAction.current?.focus();
      restoreFocus.current = false;
    }
  }, [editing]);

  function close() {
    restoreFocus.current = true;
    setEditing(false);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    const form = new FormData(event.currentTarget);
    const field = (name: keyof PersonalDetails) => String(form.get(name) ?? "").trim() || null;
    setError("");
    setPending(true);
    try {
      const response = await fetch("/api/account/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ first_name: field("first_name"), surname: field("surname"), birthdate: field("birthdate") }),
      });
      if (!response.ok) {
        const result = await response.json();
        setError(typeof result.error === "string" ? result.error : "Personal details could not be saved.");
        return;
      }
      setSaved(true);
      close();
      router.refresh();
    } catch {
      setError("Personal details could not be saved. Try again.");
    } finally {
      setPending(false);
    }
  }

  if (!editing) return <>
    <dl className="personal-settings-list">
      <div><dt>First name</dt><dd>{details.first_name ?? "Not set"}</dd></div>
      <div><dt>Surname</dt><dd>{details.surname ?? "Not set"}</dd></div>
      <div><dt>Date of birth</dt><dd>{details.birthdate ? dateLabel.format(new Date(details.birthdate)) : "Not set"}</dd></div>
    </dl>
    <div className="profile-actions">
      <button className="secondary-link" type="button" ref={editAction} onClick={() => {
        setSaved(false);
        setError("");
        setEditing(true);
      }}>Edit details</button>
      {saved && <p role="status">Personal details saved.</p>}
    </div>
  </>;

  return <form className="search-form" onSubmit={(event) => void save(event)} aria-busy={pending}>
    <fieldset disabled={pending} className="personal-settings-fields">
      <label>First name<input ref={firstName} name="first_name" autoComplete="given-name" maxLength={160} defaultValue={details.first_name ?? ""} /></label>
      <label>Surname<input name="surname" autoComplete="family-name" maxLength={160} defaultValue={details.surname ?? ""} /></label>
      <label>Date of birth (optional)<input type="date" name="birthdate" autoComplete="bday" min="0001-01-01" max={today} defaultValue={details.birthdate ?? ""} /></label>
      <div className="profile-actions">
        <button className="primary-link" type="submit">{pending ? "Saving…" : "Save changes"}</button>
        <button className="button-tertiary" type="button" onClick={close}>Cancel</button>
      </div>
    </fieldset>
    {error && <p className="content-state content-state-error" role="alert">{error}</p>}
  </form>;
}
