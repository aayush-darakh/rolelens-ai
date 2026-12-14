"use client";

import { useRouter } from "next/navigation";
import { ProfileEditor } from "@/components/profile-editor";
import type { CandidateProfile } from "@/types/career";

export function CandidateOnboarding({ profile }: { profile: CandidateProfile }) {
  const router = useRouter();
  return <ProfileEditor profile={profile} personal onboarding onSaved={() => {
    router.replace("/account");
    router.refresh();
  }} />;
}
