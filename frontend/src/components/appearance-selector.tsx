"use client";

import { useSyncExternalStore } from "react";

function subscribe(onChange: () => void) {
  window.addEventListener("rolelens:appearance-changed", onChange);
  return () => window.removeEventListener("rolelens:appearance-changed", onChange);
}

function getAppearance() {
  return document.documentElement.dataset.appearance ?? null;
}

function getServerAppearance() {
  return null;
}

export function AppearanceSelector() {
  const appearance = useSyncExternalStore(subscribe, getAppearance, getServerAppearance);

  return (
    <label className="appearance-selector">
      <span>Appearance</span>
      <select
        className="material-clear"
        value={appearance ?? "system"}
        disabled={appearance === null}
        onChange={(event) => window.dispatchEvent(new CustomEvent("rolelens:set-appearance", { detail: event.target.value }))}
      >
        <option value="light">Light</option>
        <option value="dark">Dark</option>
        <option value="system">System</option>
      </select>
    </label>
  );
}
