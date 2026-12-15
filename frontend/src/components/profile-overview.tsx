import { useId } from "react";
import { Icon } from "@/components/icon";
import { TagList } from "@/components/tag-list";
import { displayCategory } from "@/lib/display";
import type { CandidateProfile } from "@/types/career";

function PreferenceRow({ label, values, empty, tone = "neutral" }: {
  label: string; values?: string[]; empty: string; tone?: "blue" | "neutral";
}) {
  return <div className="preference-row"><dt>{label}</dt><dd><TagList items={values} empty={empty} tone={tone} /></dd></div>;
}

export function ProfileOverview({ profile, headingLevel = 2 }: { profile: CandidateProfile; headingLevel?: 2 | 3 }) {
  const id = useId();
  const hard = profile.constraints.hard_constraints;
  const Heading = headingLevel === 2 ? "h2" : "h3";
  return (
    <div className="profile-settings">
      <div className="profile-settings-columns">
        <div className="detail-card settings-group">
          <section className="settings-section" aria-labelledby={`${id}-background`}>
            <Heading id={`${id}-background`} className="section-title settings-title"><Icon name="person" />Roles and skills</Heading>
            <dl className="preference-list">
              <PreferenceRow label="Preferred roles" values={profile.preferred_roles} empty="No preferred roles saved." tone="blue" />
              <PreferenceRow label="Technical skills" values={profile.candidate_skills} empty="No technical skills saved." tone="blue" />
            </dl>
          </section>
          <section className="settings-section" aria-labelledby={`${id}-soft`}>
            <Heading id={`${id}-soft`} className="section-title settings-title"><Icon name="briefcase" />Soft preferences</Heading>
            <p className="muted-copy">These choices are saved separately from mandatory eligibility requirements.</p>
            <dl className="preference-list">
              <PreferenceRow label="Preferred locations" values={profile.location_preferences} empty="No preference set." />
              <PreferenceRow label="Preferred work modes" values={profile.work_mode_preferences.map(displayCategory)} empty="No preference set." />
              <PreferenceRow label="Preferred employment types" values={profile.constraints.employment_types?.map(displayCategory)} empty="No preference set." />
            </dl>
          </section>
        </div>
        <div className="detail-card settings-group eligibility-group">
          <section className="settings-section" aria-labelledby={`${id}-hard`}>
            <Heading id={`${id}-hard`} className="section-title settings-title"><Icon name="tracker" />Mandatory requirements</Heading>
            <p className="muted-copy">Hard constraints determine which jobs are eligible before ranking.</p>
            <dl className="preference-list">
              <PreferenceRow label="Allowed locations" values={hard?.locations} empty="Any location" />
              <PreferenceRow label="Allowed work modes" values={hard?.work_modes?.map(displayCategory)} empty="Any work mode" />
              <PreferenceRow label="Required employment types" values={hard?.employment_types?.map(displayCategory)} empty="Any employment type" />
            </dl>
          </section>
          {typeof profile.constraints.visa_sponsorship === "boolean" && (
            <section className="settings-section" aria-labelledby={`${id}-other`}>
              <Heading id={`${id}-other`} className="section-title">Other saved preferences</Heading>
              <dl className="preference-list">
                <PreferenceRow label="Visa sponsorship" values={[profile.constraints.visa_sponsorship ? "Yes" : "No"]} empty="" />
              </dl>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
