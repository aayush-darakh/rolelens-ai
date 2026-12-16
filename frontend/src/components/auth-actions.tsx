"use client";

import { signIn, signOut } from "next-auth/react";
import { useState } from "react";
import { Icon } from "@/components/icon";

export function AuthAction({ logout = false, reauthenticate = false }: { logout?: boolean; reauthenticate?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function run() {
    setFailed(false);
    setBusy(true);
    try {
      if (logout) await signOut({ redirectTo: "/" });
      else if (reauthenticate) await signIn("google", { redirectTo: "/account/privacy" }, { prompt: "select_account" });
      else await signIn("google", { redirectTo: "/account" });
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="auth-button" onClick={run} disabled={busy}>
        {logout && <Icon name="logout" />}
        {busy ? "Please wait…" : logout ? "Sign out" : reauthenticate ? "Sign in again with Google" : "Sign in with Google"}
      </button>
      {failed && <p role="alert">Authentication is unavailable. Try again.</p>}
    </>
  );
}
