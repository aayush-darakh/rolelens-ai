import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { AccountDeletion } from "@/components/account-deletion";
import { DashboardShell } from "@/components/dashboard-shell";
import { getWorkspaceAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";

export const dynamic = "force-dynamic";

export default async function AccountPrivacyPage() {
  if (!authConfig()) notFound();
  const account = await getWorkspaceAccount();
  if (!account) redirect("/sign-in?reason=session");
  return <DashboardShell page="/account/privacy" title="Privacy & security" accountRole={account.role}>
    <div className="page-heading"><h1>Privacy &amp; security</h1><Link href="/privacy" className="secondary-link">Read the privacy notice</Link></div>
    {account.role === "candidate" && <AccountDeletion accountId={account.id} />}
  </DashboardShell>;
}
