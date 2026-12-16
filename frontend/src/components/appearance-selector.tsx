"use client";

import { useSyncExternalStore } from "react";
import { Icon } from "@/components/icon";

const options = [
  { value: "light", label: "Light", icon: "sun" },
  { value: "dark", label: "Dark", icon: "moon" },
  { value: "system", label: "System", icon: "display" },
] as const;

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

function useAppearance() {
  return useSyncExternalStore(subscribe, getAppearance, getServerAppearance);
}

function setAppearance(value: string) {
  window.dispatchEvent(new CustomEvent("rolelens:set-appearance", { detail: value }));
}

export function AppearanceChoices() {
  const appearance = useAppearance();
  return <div className="appearance-choices" role="group" aria-label="Appearance">
    {options.map(({ value, label, icon }) => <button key={value} type="button" className="button-tertiary"
      aria-pressed={(appearance ?? "system") === value} disabled={appearance === null} onClick={() => setAppearance(value)}>
      <Icon name={icon} />{label}
    </button>)}
  </div>;
}

export function AppearanceSelector() {
  const appearance = useAppearance();

  return (
    <label className="appearance-selector">
      <span>Appearance</span>
      <select
        className="material-clear"
        value={appearance ?? "system"}
        disabled={appearance === null}
        onChange={(event) => setAppearance(event.target.value)}
      >
        {options.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
      </select>
    </label>
  );
}
