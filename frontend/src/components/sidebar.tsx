import Link from "next/link";
import { Icon } from "@/components/icon";
import { workspaceAreas, type WorkspacePage } from "@/lib/workspace";

const candidateAreas = [
  { name: "Candidate Profile", icon: "person", href: "/account/profile" },
  { name: "Job Recommendations", icon: "briefcase", href: "/account/recommendations" },
  { name: "Career Assistant", icon: "chat", href: "/account/assistant" },
  { name: "Saved Jobs", icon: "briefcase", href: "/account/saved" },
  { name: "Application Tracker", icon: "briefcase", href: "/account/applications" },
] as const;

function WorkspaceNavigation({ active }: { active: WorkspacePage }) {
  const personal = active.startsWith("/account");
  const admin = active === "/admin";
  const overview = admin ? "/admin" : personal ? "/account" : "/";
  return (
    <nav aria-label="Workspace">
      <ul className="nav-list">
        <li>
          <Link className={`nav-item${active === overview ? " nav-active" : ""}`} href={overview}
            aria-current={active === overview ? "page" : undefined} prefetch={personal ? false : undefined}>
            <Icon name="overview" />
            {admin ? "Admin Dashboard" : "Overview"}
          </Link>
        </li>
        {(admin ? [] : personal ? candidateAreas : workspaceAreas).map(({ name, icon, href }) => (
          <li key={name}>
            {href ? (
              <Link className={`nav-item${active === href ? " nav-active" : ""}`} href={href}
                aria-current={active === href ? "page" : undefined} prefetch={false}>
                <Icon name={icon} />
                {name}
              </Link>
            ) : (
              <button className="nav-item w-full text-left" type="button" disabled>
                <Icon name={icon} />
                {name}
                <span className="nav-soon"><span className="sr-only">Coming </span>Soon</span>
              </button>
            )}
          </li>
        ))}
      </ul>
    </nav>
  );
}

export function Sidebar({ active }: { active: WorkspacePage }) {
  return (
    <aside className="sidebar material-frosted">
      <div className="brand-row">
        <Link className="brand" href={active === "/admin" ? "/admin" : active.startsWith("/account") ? "/account" : "/"} prefetch={false}>
          <span className="brand-icon" aria-hidden="true"><span className="lens-mark" /></span>
          <span>RoleLens<span className="brand-ai"> AI</span></span>
        </Link>
      </div>
      <div className="desktop-navigation">
        <WorkspaceNavigation active={active} />
      </div>
      <details className="mobile-navigation">
        <summary>Workspace menu</summary>
        <WorkspaceNavigation active={active} />
      </details>
    </aside>
  );
}
