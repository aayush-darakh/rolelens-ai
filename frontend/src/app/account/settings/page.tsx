import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { AccountAvatar } from "@/components/account-avatar";
import { AuthAction } from "@/components/auth-actions";
import { DashboardShell } from "@/components/dashboard-shell";
import { PersonalDetailsForm } from "@/components/personal-details-form";
import { accountInitials } from "@/lib/account-display";
import { getOwnAccountDetails, personalDisplayName } from "@/lib/account-settings";
import { getToolbarIdentity, getWorkspaceAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";

const registrationDate = new Intl.DateTimeFormat("en", { dateStyle: "long", timeZone: "UTC" });

export default async function AccountSettingsPage() {
  if (!authConfig()) notFound();
  const account = await getWorkspaceAccount();
  if (!account) redirect("/sign-in?reason=session");
  const [identity, result] = await Promise.all([getToolbarIdentity(), getOwnAccountDetails()]);
  if (result.status === 401) redirect("/sign-in?reason=session");
  const roleLabel = account.role === "admin" ? "Administrator" : "Candidate";
  const details = result.data;
  const name = personalDisplayName(identity, details);
  const values = {
    first_name: details?.has_details ? details.first_name : identity.given_name ?? null,
    surname: details?.has_details ? details.surname : identity.family_name ?? null,
    birthdate: details?.birthdate ?? null,
  };

  return <DashboardShell page="/account/settings" title="My account" accountRole={account.role}>
    <div className="page-heading"><h1>My account</h1></div>
    <div className="personal-settings">
      <section className="detail-card personal-settings-panel" aria-labelledby="personal-information">
        <h2 className="section-title" id="personal-information">Personal information</h2>
        <div className="personal-settings-identity">
          <AccountAvatar initials={accountInitials(name ?? roleLabel)} picture={identity.picture} />
          <dl><dt>Display name</dt><dd>{name ?? "Not set"}</dd></dl>
        </div>
        {details ? <PersonalDetailsForm details={values} today={new Date().toISOString().slice(0, 10)} />
          : <p className="content-state content-state-error" role="alert">Personal details are temporarily unavailable.</p>}
      </section>
      <section className="detail-card personal-settings-panel" aria-labelledby="google-account">
        <h2 className="section-title" id="google-account">Connected Google account</h2>
        <dl className="personal-settings-list">
          <div><dt>Google email</dt><dd>{identity.email ?? "Unavailable from Google"}</dd></div>
          <div><dt>Sign-in method</dt><dd>Google</dd></div>
          <div><dt>Account role</dt><dd>{roleLabel}</dd></div>
          <div><dt>Registration date</dt><dd>{details ? registrationDate.format(new Date(details.registered_at)) : "Unavailable"}</dd></div>
        </dl>
      </section>
      <section className="detail-card personal-settings-panel" aria-labelledby="manage-account">
        <h2 className="section-title" id="manage-account">Account management</h2>
        <div className="profile-actions">
          <Link href="/account/privacy" className="secondary-link">Privacy &amp; security</Link>
          <Link href="/" className="button-tertiary">Explore as Guest</Link>
          <AuthAction logout />
        </div>
      </section>
    </div>
  </DashboardShell>;
}
