import type { ReactNode } from "react";
import { Header } from "@/components/header";
import { MobileNavigation, Sidebar } from "@/components/sidebar";
import { ShellFrame } from "@/components/sidebar-collapse";
import type { WorkspacePage } from "@/lib/workspace";

export function DashboardShell({ page, title, children }: { page: WorkspacePage; title: string; children: ReactNode }) {
  return (
    <ShellFrame>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <Sidebar active={page} />
      <div className="app-body min-w-0">
        <Header active={page} title={title} />
        <main id="main-content" tabIndex={-1} className="content mx-auto w-full">{children}</main>
      </div>
      <MobileNavigation active={page} />
    </ShellFrame>
  );
}
