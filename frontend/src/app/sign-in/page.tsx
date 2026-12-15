import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { AppearanceSelector } from "@/components/appearance-selector";
import { AuthAction } from "@/components/auth-actions";
import { getCurrentAccount } from "@/lib/auth";
import { allowsAuthRequest, authConfig } from "@/lib/auth-policy";

export const dynamic = "force-dynamic";

export default async function SignInPage({ searchParams }: {
  searchParams: Promise<{ error?: string; reason?: string }>;
}) {
  const config = authConfig();
  if (!config || !allowsAuthRequest(await headers(), config.origin)) notFound();
  if (await getCurrentAccount()) redirect("/account");
  const { error, reason } = await searchParams;

  return (
    <main className="auth-page">
      <h1 className="editorial-heading">Sign in to RoleLens AI</h1>
      {error ? <p role="alert">Sign-in could not be completed.</p>
        : reason === "session" && <p role="status">Sign in to continue. Your session may have expired.</p>}
      <div className="auth-actions">
        <AuthAction />
        <Link href="/">Explore as Guest</Link>
      </div>
      <AppearanceSelector />
    </main>
  );
}
