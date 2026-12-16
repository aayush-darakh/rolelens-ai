import { notFound, redirect } from "next/navigation";
import { AdminDashboard } from "@/components/admin-dashboard";
import { AdminPanelProvider } from "@/components/admin-panel";
import { DashboardShell } from "@/components/dashboard-shell";
import { getWorkspaceAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";

export const dynamic = "force-dynamic";

export default async function AdminPage() {
  if (!authConfig()) notFound();
  const account = await getWorkspaceAccount();
  if (!account) redirect("/sign-in?reason=session");
  if (account.role !== "admin") redirect("/account");
  return <AdminPanelProvider><DashboardShell page="/admin" title="Admin Dashboard">
    <div className="page-heading"><h1>Admin Dashboard</h1></div>
    <AdminDashboard />
  </DashboardShell></AdminPanelProvider>;
}
