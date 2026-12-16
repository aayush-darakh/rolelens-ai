import Link from "next/link";
import { AccountAvatar } from "@/components/account-avatar";
import { AdminBreadcrumb } from "@/components/admin-panel";
import { AppearanceChoices } from "@/components/appearance-selector";
import { AuthAction } from "@/components/auth-actions";
import { Icon } from "@/components/icon";
import { ShellPopover } from "@/components/shell-popover";
import { WorkspaceBrand } from "@/components/sidebar";
import { SidebarToggle } from "@/components/sidebar-collapse";
import { accountInitials } from "@/lib/account-display";
import { getCurrentAccount, getToolbarIdentity } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";
import { publicDemo } from "@/lib/demo-access";
import { getWorkspaceNavigation, type WorkspacePage } from "@/lib/workspace";

const workspaceNames = {
  guest: "Guest Workspace",
  candidate: "Candidate Workspace",
  admin: "Administrator Workspace",
} as const;

const breadcrumbNames: Partial<Record<WorkspacePage, string>> = {
  "/recommendations": "Discover",
  "/account/recommendations": "Discover",
  "/profile": "Profile",
  "/account/profile": "Profile",
  "/account/applications": "Applications",
  "/insights": "Insights",
};

export async function Header({ active, title }: { active: WorkspacePage; title: string }) {
  const { role, primary } = getWorkspaceNavigation(active);
  const configured = role === "guest" && authConfig();
  const account = configured ? await getCurrentAccount() : null;
  const accountRole = role === "guest" ? account?.role : role;
  const accountLabel = accountRole === "admin" ? "Administrator" : accountRole === "candidate" ? "Candidate" : "Guest";
  const identity = accountRole ? await getToolbarIdentity() : undefined;
  const displayName = identity?.name ?? accountLabel;
  const avatar = accountRole
    ? <AccountAvatar initials={accountInitials(displayName)} picture={identity?.picture} />
    : <span className="account-avatar" aria-hidden="true"><Icon name="person" /></span>;

  return <header className="topbar material-frosted">
    <div className="topbar-content">
      <div className="toolbar-leading">
        <SidebarToggle />
        <WorkspaceBrand home={primary[0].href} compact />
        <div className="toolbar-context">
          <nav aria-label="Breadcrumb" className="breadcrumbs">
            <span className="breadcrumb-root">{workspaceNames[role]}</span>
            <span aria-hidden="true" className="breadcrumb-divider">/</span>
            {role === "admin" ? <AdminBreadcrumb /> : <span className="breadcrumb-current" aria-current="page">{breadcrumbNames[active] ?? title}</span>}
          </nav>
          {role === "guest" && <p className="environment-label">{publicDemo() ? "Read-only demo" : "Local development"}</p>}
        </div>
      </div>
      <div className="toolbar-actions">
        <ShellPopover variant="appearance" label="Appearance" triggerContent={<>
          <Icon name="sun" /><span className="toolbar-trigger-label">Appearance</span><Icon name="chevron" />
        </>}>
          <AppearanceChoices />
        </ShellPopover>
        <ShellPopover variant="account" label={accountRole ? `${displayName} account` : "Guest account and links"}
          triggerContent={<>{avatar}<span className="toolbar-trigger-label">{displayName}</span><Icon name="chevron" /></>}>
          <div className="toolbar-account-identity">
            {avatar}
            <div>
              <strong>{displayName}</strong>
              {identity?.email && <span>{identity.email}</span>}
              {identity?.name && <span>{accountLabel}</span>}
            </div>
          </div>
          <div className="account-section">
            {accountRole === "candidate" && <>
              <Link className="button-tertiary" href="/account" prefetch={false}><Icon name="overview" />My account</Link>
              <Link className="button-tertiary" href="/account/profile" prefetch={false}><Icon name="person" />Profile</Link>
              <Link className="button-tertiary" href="/account/privacy" prefetch={false}><Icon name="shield" />Account privacy</Link>
            </>}
            {accountRole === "admin" && <Link className="button-tertiary" href="/admin" prefetch={false}><Icon name="overview" />Admin dashboard</Link>}
            {!accountRole && configured && <Link className="button-tertiary" href="/sign-in" prefetch={false}><Icon name="person" />Sign in</Link>}
            <Link className="button-tertiary" href="/privacy" prefetch={false}><Icon name="shield" />Privacy notice</Link>
            {role !== "guest" && <Link className="button-tertiary" href="/" prefetch={false}><Icon name="overview" />Explore as Guest</Link>}
          </div>
          {accountRole && <>
            <div className="account-section">
              <p className="account-section-label">Appearance</p>
              <AppearanceChoices />
            </div>
            <div className="account-section"><AuthAction logout /></div>
          </>}
        </ShellPopover>
      </div>
    </div>
  </header>;
}
