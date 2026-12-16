"use client";

import { useId, type ReactNode } from "react";
import { Icon } from "@/components/icon";

export function ShellPopover({ variant, label, selected = false, triggerContent, children }: {
  variant: "more" | "account" | "appearance";
  label: string;
  selected?: boolean;
  triggerContent?: ReactNode;
  children: ReactNode;
}) {
  const id = useId();
  const trigger = variant === "more"
    ? `nav-item dock-more${selected ? " nav-active material-clear" : ""}`
    : `button-tertiary toolbar-trigger ${variant}-trigger material-clear`;
  const popover = variant === "more" ? "mobile-overflow" : `toolbar-popover ${variant}-popover`;

  return (
    <>
      <button type="button" className={trigger} popoverTarget={id} aria-controls={id} aria-label={label}
        onClick={(event) => event.currentTarget.focus()}>
        {triggerContent ?? <><Icon name="more" /><span>{label}</span></>}
      </button>
      <div id={id} popover="auto" className={`workspace-popover ${popover} material-frosted material-frosted-dialog`}
        onToggle={(event) => {
          if (event.newState === "open") {
            const first = variant === "appearance"
              ? event.currentTarget.querySelector<HTMLElement>('button[aria-pressed="true"]:not(:disabled)')
              : event.currentTarget.querySelector<HTMLElement>("a[href], button:not(:disabled)");
            first?.focus();
          }
        }}
        onClick={(event) => {
          // Leave the popover open if a link is being opened in another tab.
          if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
          if (event.target instanceof Element && event.target.closest("a[href]")) event.currentTarget.hidePopover();
        }}>
        {children}
      </div>
    </>
  );
}
