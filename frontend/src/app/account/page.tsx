import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import { AuthAction } from "@/components/auth-actions";
import { getWorkspaceAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";

export const dynamic = "force-dynamic";

export default async function AccountPage() {
  if (!authConfig()) notFound();
  const account = await getWorkspaceAccount();
  if (!account) redirect("/sign-in?reason=session");

  return (
    <main className="auth-page">
      <h1>Your account</h1>
      <p>You are signed in. Career tools are available through the guest demo.</p>
      <div className="auth-actions">
        <AuthAction logout />
        <Link href="/">Explore as Guest</Link>
      </div>
    </main>
  );
}
