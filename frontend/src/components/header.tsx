import Link from "next/link";
import { AppearanceSelector } from "@/components/appearance-selector";
import { AuthAction } from "@/components/auth-actions";
import { ShellPopover } from "@/components/shell-popover";
import { WorkspaceBrand } from "@/components/sidebar";
import { getCurrentAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";
import { publicDemo } from "@/lib/demo-access";
import { getWorkspaceNavigation, type WorkspacePage } from "@/lib/workspace";

export async function Header({ active, title }: { active: WorkspacePage; title: string }) {
  const { role, primary } = getWorkspaceNavigation(active);
  const personal = role !== "guest";
  const configured = personal ? null : authConfig();
  const account = configured ? await getCurrentAccount() : null;
  return (
    <header className="topbar material-frosted">
      <div className="topbar-content">
        <WorkspaceBrand home={primary[0].href} compact />
        <div className="toolbar-context">
          <p className="breadcrumbs"><span className="breadcrumb-root">Workspace</span><span aria-hidden="true">/</span>{title}</p>
          {!personal && <p className="environment-label">{publicDemo() ? "Read-only demo" : "Local development"}</p>}
        </div>
        <div className="toolbar-actions">
          <AppearanceSelector />
          {personal ? (
            <ShellPopover variant="account" label="Account">
              <Link className="button-tertiary" href="/account" prefetch={false}>My account</Link>
              {role === "candidate" && <Link className="button-tertiary" href="/account/privacy" prefetch={false}>Account privacy</Link>}
              <Link className="button-tertiary" href="/privacy" prefetch={false}>Privacy notice</Link>
              <Link className="button-tertiary" href="/" prefetch={false}>Explore as Guest</Link>
              <AuthAction logout />
            </ShellPopover>
          ) : <div className="guest-toolbar-links">
            {configured && <Link className="button-tertiary" href={account ? "/account" : "/sign-in"} prefetch={false}>
              {account ? "My account" : "Sign in"}
            </Link>}
            <Link href="/privacy" className="button-tertiary">Privacy</Link>
          </div>}
        </div>
      </div>
    </header>
  );
}
