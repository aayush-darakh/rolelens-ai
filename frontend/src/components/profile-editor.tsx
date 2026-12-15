"use client";

import { useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Icon } from "@/components/icon";
import { displayCategory } from "@/lib/display";
import { diffProfile, employmentTypes, hardConstraintIssues, profileFields, toProfileDraft, validateProfileList, workModes } from "@/lib/profile-edit";
import { requestProfile } from "@/lib/profile-request";
import type { CandidateProfile } from "@/types/career";
import type { ProfileField, ProfileIssues, ProfilePatch, ProfileSave } from "@/types/profile";

type FieldProps = { field: ProfileField; values: string[]; update: (values: string[]) => void; issue?: string };

function EditableList({ field, values, update, issue, placeholder, name }: FieldProps & { placeholder: string; name: string }) {
  const id = useId();
  const [input, setInput] = useState("");
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const message = error || issue;

  function add() {
    if (!input.trim()) return;
    const result = validateProfileList(field, [...values, input]);
    if ("message" in result) {
      setError(result.message);
      return;
    }
    update(result.values);
    setInput("");
    setError("");
    inputRef.current?.focus();
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== "Enter" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    add();
  }

  return (
    <div className="profile-field">
      <label htmlFor={id}>{profileFields[field].label}</label>
      {values.length > 0 && <ul className="tag-list editable-tags">
        {values.map((value) => (
          <li className="value-tag value-tag-blue" key={value}>
            <span>{value}</span>
            <button type="button" className="icon-button remove-tag" aria-label={`Remove ${name} ${value}`}
              onClick={() => { setError(""); update(values.filter((item) => item !== value)); }}>
              <span aria-hidden="true">×</span>
            </button>
          </li>
        ))}
      </ul>}
      <div className="add-profile-value">
        <input id={id} name={field} ref={inputRef} type="text" placeholder={placeholder}
          value={input} onChange={(event) => { setInput(event.target.value); setError(""); }} onKeyDown={onKeyDown}
          aria-invalid={Boolean(message)} aria-describedby={message ? `${id}-error` : undefined} />
        <button type="button" className="refresh-button" onClick={add} disabled={!input.trim()} aria-label={`Add ${name}`}>Add</button>
      </div>
      {message && <p id={`${id}-error`} className="field-error" role="alert">{message}</p>}
    </div>
  );
}

function PreferenceOptions({ field, values, update, issue, options, empty }: FieldProps & { options: readonly string[]; empty: string }) {
  const id = useId();
  return (
    <fieldset className="profile-field" aria-describedby={issue ? `${id}-error` : `${id}-hint`}>
      <legend>{profileFields[field].label}</legend>
      <div className="preference-options">
        {options.map((option) => (
          <label key={option}>
            <input type="checkbox" checked={values.includes(option)} onChange={(event) => {
              update(event.target.checked ? [...values, option] : values.filter((value) => value !== option));
            }} />
            {displayCategory(option)}
          </label>
        ))}
      </div>
      <p id={`${id}-hint`} className="muted-copy field-hint">{empty}</p>
      {issue && <p id={`${id}-error`} className="field-error" role="alert">{issue}</p>}
    </fieldset>
  );
}

const textFields = ["candidate_skills", "preferred_roles", "location_preferences", "constraints.hard_constraints.locations"] as const;

export function ProfileEditor({ profile, onCancel, onSaved, personal = false, onboarding = false }: {
  profile: CandidateProfile;
  onCancel?: () => void;
  onSaved: (result: ProfileSave) => void;
  personal?: boolean;
  onboarding?: boolean;
}) {
  const [draft, setDraft] = useState(() => toProfileDraft(profile));
  const [issues, setIssues] = useState<ProfileIssues>({});
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const inFlight = useRef(false);
  const conflicts = hardConstraintIssues(draft);

  function props(field: ProfileField): FieldProps {
    return {
      field, values: draft[field], issue: conflicts[field] ?? issues[field],
      update: (values) => {
        setDraft((current) => ({ ...current, [field]: values }));
        setIssues((current) => ({ ...current, [field]: undefined }));
        setError("");
      },
    };
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (inFlight.current) return;
    const pending = new FormData(event.currentTarget);
    const unadded: ProfileIssues = {};
    for (const field of textFields) {
      if (String(pending.get(field) ?? "").trim()) unadded[field] = "Add or clear this value before saving.";
    }
    if (Object.keys(unadded).length || Object.keys(conflicts).length) {
      setIssues(unadded);
      setError("Review the highlighted profile fields.");
      return;
    }
    const patch = diffProfile(toProfileDraft(profile), draft);
    if (!onboarding && !Object.keys(patch).length) {
      onSaved({ profile, changed: false });
      return;
    }
    await persist(patch);
  }

  async function persist(patch: ProfilePatch) {
    if (inFlight.current) return;
    setError("");
    setIssues({});
    inFlight.current = true;
    setSaving(true);
    const result = await requestProfile<ProfileSave>(personal ? "/api/candidate/profile" : "/api/profile", {
      method: personal ? "POST" : "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    });
    inFlight.current = false;
    setSaving(false);
    if (result.ok) onSaved(result.data);
    else {
      setError(result.error.message);
      setIssues(result.error.fields ?? {});
    }
  }

  return (
    <form className="profile-editor" aria-label="Edit candidate profile" onSubmit={(event) => void save(event)}>
      <fieldset disabled={saving} className="profile-editor-fields">
        <legend className="sr-only">Profile preferences</legend>
        <section className="detail-card settings-group editor-group" aria-labelledby="edit-background-title">
          <h2 id="edit-background-title" className="section-title settings-title"><Icon name="person" />Roles and skills</h2>
          <div className="profile-field-grid">
            <EditableList {...props("candidate_skills")} name="skill" placeholder="e.g. Docker" />
            <EditableList {...props("preferred_roles")} name="role" placeholder="e.g. Data Engineer" />
          </div>
        </section>
        <section className="detail-card settings-group editor-group" aria-labelledby="edit-soft-title">
          <h2 id="edit-soft-title" className="section-title settings-title"><Icon name="briefcase" />Soft preferences</h2>
          <p className="muted-copy">Your preferences can be saved without excluding listings.</p>
          <div className="profile-field-grid">
            <EditableList {...props("location_preferences")} name="preferred location" placeholder="e.g. Bengaluru, India" />
            <PreferenceOptions {...props("work_mode_preferences")} options={workModes} empty="Leave all unchecked for no preference." />
            <PreferenceOptions {...props("constraints.employment_types")} options={employmentTypes} empty="Leave all unchecked for no preference." />
          </div>
        </section>
        {!onboarding && <section className="detail-card settings-group editor-group eligibility-group" aria-labelledby="edit-hard-title">
          <h2 id="edit-hard-title" className="section-title settings-title"><Icon name="tracker" />Mandatory requirements</h2>
          <p className="muted-copy">Jobs must meet these requirements. When Remote and another mode are allowed, the location restriction applies to non-remote jobs.</p>
          <div className="profile-field-grid">
            <PreferenceOptions {...props("constraints.hard_constraints.work_modes")} options={workModes} empty="Leave all unchecked to allow any work mode." />
            <PreferenceOptions {...props("constraints.hard_constraints.employment_types")} options={employmentTypes} empty="Leave all unchecked to allow any employment type." />
            <EditableList {...props("constraints.hard_constraints.locations")} name="allowed location" placeholder="City or full location label" />
          </div>
        </section>}
        {error && <div className="content-state content-state-error" role="alert">{error}</div>}
        <div className="profile-actions profile-editor-actions editor-action-bar">
          {onboarding ? <button className="refresh-button" type="button" onClick={() => void persist({})}>Skip for now</button>
            : <button className="refresh-button" type="button" onClick={onCancel}>Cancel</button>}
          <button className="primary-link profile-primary" type="submit">
            {saving ? "Saving changes…" : onboarding ? "Save and continue" : "Save Changes"}
          </button>
        </div>
      </fieldset>
    </form>
  );
}
