"use client";

import { createContext, useContext, useState, type ReactNode } from "react";

type AdminPanel = "Overview" | "Users" | "Jobs" | "Audit";
const AdminPanelContext = createContext<{ panel: AdminPanel; setPanel: (panel: AdminPanel) => void }>({
  panel: "Overview", setPanel: () => {},
});

export function AdminPanelProvider({ children }: { children: ReactNode }) {
  const [panel, setPanel] = useState<AdminPanel>("Overview");
  return <AdminPanelContext.Provider value={{ panel, setPanel }}>{children}</AdminPanelContext.Provider>;
}

export function useAdminPanel() {
  return useContext(AdminPanelContext);
}

export function AdminBreadcrumb() {
  const { panel } = useAdminPanel();
  return <span className="breadcrumb-current" aria-current="location">{panel}</span>;
}
