"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

export function RefreshStatus({ label = "Refresh status", pendingLabel = "Checking status…" }: {
  label?: string;
  pendingLabel?: string;
}) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();

  return (
    <button className="refresh-button" type="button" disabled={pending}
      onClick={() => startTransition(() => router.refresh())}>
      <span className="refresh-icon" aria-hidden="true" />
      {pending ? pendingLabel : label}
    </button>
  );
}
