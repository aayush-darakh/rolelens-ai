"use client";

import { signIn, signOut } from "next-auth/react";
import { useState } from "react";

export function AuthAction({ logout = false }: { logout?: boolean }) {
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function run() {
    setFailed(false);
    setBusy(true);
    try {
      if (logout) await signOut({ redirectTo: "/" });
      else await signIn("google", { redirectTo: "/account" });
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  return (
    <>
      <button type="button" className="auth-button" onClick={run} disabled={busy}>
        {busy ? "Please wait…" : logout ? "Sign out" : "Sign in with Google"}
      </button>
      {failed && <p role="alert">Authentication is unavailable. Try again.</p>}
    </>
  );
}
