import type { ReactNode } from "react";
import { Header } from "@/components/header";
import { Sidebar } from "@/components/sidebar";
import type { WorkspacePage } from "@/lib/workspace";

export function DashboardShell({ page, title, children }: { page: WorkspacePage; title: string; children: ReactNode }) {
  return (
    <div className="app-shell min-h-screen">
      <a className="skip-link" href="#main-content">Skip to content</a>
      <Sidebar active={page} />
      <div className="app-body min-w-0">
        <Header page={title} personal={page.startsWith("/account") || page === "/admin"} candidate={page.startsWith("/account")} />
        <main id="main-content" tabIndex={-1} className="content mx-auto w-full">{children}</main>
      </div>
    </div>
  );
}
