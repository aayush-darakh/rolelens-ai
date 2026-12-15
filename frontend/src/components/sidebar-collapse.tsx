"use client";

import { useSyncExternalStore, type ReactNode } from "react";
import { Icon } from "@/components/icon";

const storageKey = "rolelens.sidebar";
const changeEvent = "rolelens:sidebar-changed";
let preference: boolean | undefined;

function readPreference() {
  try {
    return window.localStorage.getItem(storageKey) === "collapsed";
  } catch {
    return false;
  }
}

function getPreference() {
  return preference ??= readPreference();
}

function getServerPreference() {
  return false;
}

function subscribe(onChange: () => void) {
  function onStorage(event: StorageEvent) {
    if (event.key !== storageKey && event.key !== null) return;
    preference = readPreference();
    onChange();
  }
  window.addEventListener("storage", onStorage);
  window.addEventListener(changeEvent, onChange);
  return () => {
    window.removeEventListener("storage", onStorage);
    window.removeEventListener(changeEvent, onChange);
  };
}

function useSidebarPreference() {
  return useSyncExternalStore(subscribe, getPreference, getServerPreference);
}

export function ShellFrame({ children }: { children: ReactNode }) {
  const collapsed = useSidebarPreference();
  return <div className="app-shell" data-sidebar={collapsed ? "collapsed" : "expanded"}>{children}</div>;
}

export function SidebarToggle() {
  const collapsed = useSidebarPreference();
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";

  function toggleSidebar() {
    preference = !collapsed;
    try {
      window.localStorage.setItem(storageKey, preference ? "collapsed" : "expanded");
    } catch {
      // Keep the preference for the current session when browser storage is unavailable.
    }
    window.dispatchEvent(new Event(changeEvent));
  }

  return (
    <button className="icon-button sidebar-toggle" type="button" aria-label={label} title={label}
      aria-expanded={!collapsed} aria-controls="workspace-sidebar" onClick={toggleSidebar}>
      <Icon name="sidebar" />
    </button>
  );
}
