import type { ReactNode } from "react";
import { Header } from "@/components/header";
import { MobileNavigation, Sidebar } from "@/components/sidebar";
import { ShellFrame } from "@/components/sidebar-collapse";
import type { WorkspacePage } from "@/lib/workspace";

export function DashboardShell({ page, title, accountRole, children }: {
  page: WorkspacePage; title: string; accountRole?: "candidate" | "admin"; children: ReactNode;
}) {
  const navigation = { active: page, accountRole };
  return (
    <ShellFrame>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <Sidebar {...navigation} />
      <div className="app-body min-w-0">
        <Header {...navigation} title={title} />
        <main id="main-content" tabIndex={-1} className="content mx-auto w-full">{children}</main>
      </div>
      <MobileNavigation {...navigation} />
    </ShellFrame>
  );
}
