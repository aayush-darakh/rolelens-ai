import { useId } from "react";
import { Icon } from "@/components/icon";
import { TagList } from "@/components/tag-list";
import { displayCategory } from "@/lib/display";
import type { CandidateProfile } from "@/types/career";

function PreferenceRow({ label, values, empty }: { label: string; values?: string[]; empty: string }) {
  return <div className="preference-row"><dt>{label}</dt><dd><TagList items={values} empty={empty} /></dd></div>;
}

export function ProfileOverview({ profile }: { profile: CandidateProfile }) {
  const id = useId();
  const hard = profile.constraints.hard_constraints;
  return (
    <div className="profile-grid">
      <section className="detail-card detail-card-feature" aria-labelledby={`${id}-roles`}>
        <span className="feature-icon"><Icon name="briefcase" /></span>
        <h2 id={`${id}-roles`} className="section-title">Preferred roles</h2>
        <TagList items={profile.preferred_roles} empty="No preferred roles saved." tone="blue" />
      </section>
      <section className="detail-card detail-card-feature" aria-labelledby={`${id}-skills`}>
        <span className="feature-icon"><Icon name="person" /></span>
        <h2 id={`${id}-skills`} className="section-title">Technical skills</h2>
        <TagList items={profile.candidate_skills} empty="No technical skills saved." tone="blue" />
      </section>
      <section className="detail-card" aria-labelledby={`${id}-soft`}>
        <h2 id={`${id}-soft`} className="section-title">Soft preferences</h2>
        <p className="muted-copy">Saved choices that do not exclude listings from search.</p>
        <dl className="preference-list">
          <PreferenceRow label="Preferred locations" values={profile.location_preferences} empty="No preference set." />
          <PreferenceRow label="Preferred work modes" values={profile.work_mode_preferences.map(displayCategory)} empty="No preference set." />
          <PreferenceRow label="Preferred employment types" values={profile.constraints.employment_types?.map(displayCategory)} empty="No preference set." />
        </dl>
      </section>
      <section className="detail-card" aria-labelledby={`${id}-hard`}>
        <h2 id={`${id}-hard`} className="section-title">Hard constraints</h2>
        <p className="muted-copy">Mandatory requirements applied before jobs are ranked.</p>
        <dl className="preference-list">
          <PreferenceRow label="Allowed locations" values={hard?.locations} empty="Any location" />
          <PreferenceRow label="Allowed work modes" values={hard?.work_modes?.map(displayCategory)} empty="Any work mode" />
          <PreferenceRow label="Required employment types" values={hard?.employment_types?.map(displayCategory)} empty="Any employment type" />
        </dl>
      </section>
      {typeof profile.constraints.visa_sponsorship === "boolean" && (
        <section className="detail-card" aria-labelledby={`${id}-other`}>
          <h2 id={`${id}-other`} className="section-title">Other saved preferences</h2>
          <dl className="preference-list">
            <PreferenceRow label="Visa sponsorship" values={[profile.constraints.visa_sponsorship ? "Yes" : "No"]} empty="" />
          </dl>
        </section>
      )}
    </div>
  );
}
