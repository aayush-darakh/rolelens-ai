import Link from "next/link";
import { AppearanceSelector } from "@/components/appearance-selector";
import { AuthAction } from "@/components/auth-actions";
import { getCurrentAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";
import { publicDemo } from "@/lib/demo-access";

export async function Header({ page, personal = false, candidate = false }: { page: string; personal?: boolean; candidate?: boolean }) {
  const configured = personal ? null : authConfig();
  const account = configured ? await getCurrentAccount() : null;
  return (
    <header className="topbar material-frosted">
      <div className="topbar-content mx-auto flex items-center justify-between">
        <p className="breadcrumbs"><span>Workspace</span><span aria-hidden="true">/</span>{page}</p>
        <div className="header-session">
          {personal ? <details className="account-menu">
            <summary>Account</summary>
            <div className="account-menu-items material-frosted">
              <Link href="/account" prefetch={false}>My account</Link>
              {candidate && <Link href="/account/privacy" prefetch={false}>Account privacy</Link>}
              <Link href="/" prefetch={false}>Explore as Guest</Link>
              <AuthAction logout />
            </div>
          </details> : <p className="environment-label">{publicDemo() ? "Read-only demo" : "Local development"}</p>}
          {configured && <Link href={account ? "/account" : "/sign-in"} prefetch={false}>
            {account ? "My account" : "Sign in"}
          </Link>}
        </div>
        <div className="header-preferences">
          <AppearanceSelector />
          <Link href="/privacy" className="secondary-link">Privacy</Link>
        </div>
      </div>
    </header>
  );
}
