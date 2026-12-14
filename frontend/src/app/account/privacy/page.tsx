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
  if (account.role !== "candidate") redirect("/admin");
  return <DashboardShell page="/account/privacy" title="Account Privacy">
    <div className="page-heading"><h1>Account privacy</h1><Link href="/privacy" className="secondary-link">Read the privacy notice</Link></div>
    <AccountDeletion accountId={account.id} />
  </DashboardShell>;
}
