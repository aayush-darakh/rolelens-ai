import Link from "next/link";
import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { AuthAction } from "@/components/auth-actions";
import { OrbitArtwork } from "@/components/orbit-artwork";
import { PublicPageHeader } from "@/components/public-page-header";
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
    <div className="public-page">
      <PublicPageHeader />
      <main className="detail-card sign-in-layout">
        <div className="sign-in-brand">
          <p className="sign-in-statement">Find your next direction.</p>
          <OrbitArtwork />
        </div>
        <section className="sign-in-controls" aria-labelledby="sign-in-title">
          <h1 id="sign-in-title">Sign in to RoleLens AI</h1>
          <p className="muted-copy">Open your private career workspace to save jobs, track applications, and return to your conversations.</p>
          {error ? <p className="content-state content-state-error" role="alert">Sign-in could not be completed.</p>
            : reason === "session" && <p className="content-state" role="status">Sign in to continue. Your session may have expired.</p>}
          <div className="sign-in-actions">
            <AuthAction />
            <Link href="/" className="secondary-link">Explore as Guest</Link>
          </div>
          <Link href="/privacy" className="public-text-link">Privacy notice</Link>
        </section>
      </main>
    </div>
  );
}
