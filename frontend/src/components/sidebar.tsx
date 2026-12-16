import Link from "next/link";
import { Icon } from "@/components/icon";
import { ShellPopover } from "@/components/shell-popover";
import { getWorkspaceCurrent, getWorkspaceNavigation, type WorkspacePage } from "@/lib/workspace";

type Destination = ReturnType<typeof getWorkspaceNavigation>["primary"][number];

function WorkspaceLinks({ destinations, active }: { destinations: readonly Destination[]; active: WorkspacePage }) {
  return destinations.map(({ href, name, shortName, icon }) => {
    const current = getWorkspaceCurrent(active, href);
    return (
      <li key={href}>
        <Link href={href} prefetch={false} aria-label={name} title={name} aria-current={current}
          className={`nav-item${current ? " nav-active material-clear" : ""}`}>
          <Icon name={icon} />
          <span className="nav-label">{name}</span>
          <span className="nav-short-label" aria-hidden="true">{shortName}</span>
        </Link>
      </li>
    );
  });
}

export function WorkspaceBrand({ home, compact = false }: { home: WorkspacePage; compact?: boolean }) {
  return (
    <Link className={`brand${compact ? " toolbar-brand" : ""}`} href={home} prefetch={false} aria-label="RoleLens AI workspace">
      <span className="brand-icon" aria-hidden="true"><span className="lens-mark" /></span>
      <span className="brand-wordmark">RoleLens<span className="brand-ai"> AI</span></span>
    </Link>
  );
}

type NavigationProps = { active: WorkspacePage; accountRole?: "candidate" | "admin" };

export function Sidebar({ active, accountRole }: NavigationProps) {
  const { primary, more, role } = getWorkspaceNavigation(active, accountRole);
  return (
    <aside id="workspace-sidebar" className="workspace-sidebar material-frosted">
      <div className="brand-row">
        <WorkspaceBrand home={primary[0].href} />
      </div>
      <nav className="sidebar-navigation" aria-label="Workspace">
        <ul className="nav-list"><WorkspaceLinks destinations={primary} active={active} /></ul>
        {more.length > 0 && <div className="nav-group">
          <p className="nav-group-label">{role === "candidate" ? "Manage" : "Resources"}</p>
          <ul className="nav-list"><WorkspaceLinks destinations={more} active={active} /></ul>
        </div>}
      </nav>
    </aside>
  );
}

export function MobileNavigation({ active, accountRole }: NavigationProps) {
  const { primary, more, role } = getWorkspaceNavigation(active, accountRole);
  const inMore = more.some(({ href }) => getWorkspaceCurrent(active, href));
  return (
    <nav className="mobile-dock material-frosted" data-workspace={role} aria-label="Workspace">
      <ul className="dock-list">
        <WorkspaceLinks destinations={primary} active={active} />
        {more.length > 0 && <li>
          <ShellPopover variant="more" label="More" selected={inMore}>
            <ul className="nav-list"><WorkspaceLinks destinations={more} active={active} /></ul>
          </ShellPopover>
        </li>}
      </ul>
    </nav>
  );
}
