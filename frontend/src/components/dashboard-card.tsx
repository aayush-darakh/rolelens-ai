import Link from "next/link";
import { Icon } from "@/components/icon";
import type { WorkspaceArea } from "@/lib/workspace";

export function DashboardCard({ name, description, icon, href }: WorkspaceArea) {
  return (
    <article className={`feature-card${href ? " feature-card-link" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <span className="feature-icon"><Icon name={icon} /></span>
        {!href && <span className="coming-soon">Coming soon</span>}
      </div>
      <h3>{href ? <Link href={href} prefetch={false}>{name}</Link> : name}</h3>
      <p className="empty-state">{description}</p>
    </article>
  );
}
