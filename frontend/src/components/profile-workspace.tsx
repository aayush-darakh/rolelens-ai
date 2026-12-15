"use client";

import { useState, type ReactNode } from "react";
import { PreferenceHistory } from "@/components/preference-history";
import { ProfileEditor } from "@/components/profile-editor";
import { ProfileOverview } from "@/components/profile-overview";
import { requestProfile } from "@/lib/profile-request";
import type { CandidateProfile } from "@/types/career";
import type { ProfileSave } from "@/types/profile";

export function ProfileHeading({ children }: { children?: ReactNode }) {
  return (
    <div className="page-heading settings-heading">
      <div><h1>Candidate Profile</h1><p>Manage the skills and preferences used in your recommendations.</p></div>
      {children}
    </div>
  );
}

export function ProfileWorkspace({ initialProfile, initiallyEditing = false, personal = false }: {
  initialProfile: CandidateProfile; initiallyEditing?: boolean; personal?: boolean;
}) {
  const [profile, setProfile] = useState(initialProfile);
  const [editing, setEditing] = useState(initiallyEditing);
  const [refreshing, setRefreshing] = useState(false);
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState<{ text: string; tone: "saved" | "neutral" | "error" }>();

  async function refresh() {
    if (refreshing || editing) return;
    setNotice(undefined);
    setRefreshing(true);
    const result = await requestProfile<CandidateProfile>(personal ? "/api/candidate/profile" : "/api/profile");
    if (result.ok) setProfile(result.data);
    else setNotice({ text: result.error.message, tone: "error" });
    setRevision((value) => value + 1);
    setRefreshing(false);
  }

  function saved(result: ProfileSave) {
    setProfile(result.profile);
    setEditing(false);
    if (result.changed) setRevision((value) => value + 1);
    setNotice(result.changed ? { text: "Profile changes saved.", tone: "saved" } : { text: "No changes to save.", tone: "neutral" });
  }

  return (
    <>
      <ProfileHeading>
        {!editing && <div className="profile-actions">
          <button className="refresh-button" type="button" disabled={refreshing} onClick={() => void refresh()}>
            <span className="refresh-icon" aria-hidden="true" />{refreshing ? "Refreshing profile…" : "Refresh profile"}
          </button>
          <button className="primary-link profile-primary" type="button" disabled={refreshing}
            onClick={() => { setNotice(undefined); setEditing(true); }}>Edit Profile</button>
        </div>}
      </ProfileHeading>
      {notice && <div className={`content-state profile-notice ${notice.tone === "error" ? "content-state-error" : notice.tone === "saved" ? "profile-success" : ""}`}
        role={notice.tone === "error" ? "alert" : "status"}>{notice.text}</div>}
      {editing ? <ProfileEditor profile={profile} onCancel={() => setEditing(false)} onSaved={saved} personal={personal} /> : <ProfileOverview profile={profile} />}
      <PreferenceHistory revision={revision} personal={personal} />
    </>
  );
}
