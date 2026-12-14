import "server-only";

import { headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { getSessionReference } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";
import { readCandidateProfile } from "@/lib/candidate";

export async function loadCandidateProfile() {
  if (!authConfig()) notFound();
  const profile = await readCandidateProfile(await getSessionReference(await headers()));
  if (!profile.ok && profile.error.code === "authentication_required") redirect("/sign-in?reason=session");
  if (!profile.ok && profile.error.code === "candidate_required") redirect("/account");
  return profile;
}
