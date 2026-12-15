"use client";

import { useId, type ReactNode } from "react";
import { Icon } from "@/components/icon";

export function ShellPopover({ variant, label, selected = false, children }: {
  variant: "more" | "account";
  label: string;
  selected?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  const trigger = variant === "more"
    ? `nav-item dock-more${selected ? " nav-active material-clear" : ""}`
    : "button-tertiary account-trigger";
  const popover = variant === "more" ? "mobile-overflow" : "account-popover";

  return (
    <>
      <button type="button" className={trigger} popoverTarget={id} aria-controls={id}
        onClick={(event) => event.currentTarget.focus()}>
        <Icon name={variant === "more" ? "more" : "person"} />
        <span>{label}</span>
      </button>
      <div id={id} popover="auto" className={`workspace-popover ${popover} material-frosted material-frosted-dialog`}
        onToggle={(event) => {
          if (event.newState === "open") event.currentTarget.querySelector<HTMLElement>("a[href], button:not(:disabled)")?.focus();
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
