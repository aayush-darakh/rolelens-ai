import type { Metadata } from "next";
import { headers } from "next/headers";
import { Suspense } from "react";
import { DashboardShell } from "@/components/dashboard-shell";
import { ProfileHeading, ProfileWorkspace } from "@/components/profile-workspace";
import { RefreshStatus } from "@/components/refresh-status";
import { fetchDemoProfile } from "@/lib/demo-profile";
import { isLocalRequest } from "@/lib/local-demo";

export const metadata: Metadata = { title: "Candidate Profile | RoleLens AI" };
export const dynamic = "force-dynamic";

async function ProfileSnapshot({ searchParams }: { searchParams: PageProps<"/profile">["searchParams"] }) {
  if (!isLocalRequest(await headers())) {
    return <><ProfileHeading /><div className="content-state" role="alert">The candidate profile is available only in the local demo.</div></>;
  }

  const result = await fetchDemoProfile();
  if (!result.ok) return <>
    <ProfileHeading><RefreshStatus label="Refresh profile" pendingLabel="Refreshing profile…" /></ProfileHeading>
    <div className="content-state content-state-error" role="alert">{result.error.message}</div>
  </>;

  return <ProfileWorkspace initialProfile={result.data} initiallyEditing={(await searchParams).edit === "1"} />;
}

export default function CandidateProfilePage({ searchParams }: PageProps<"/profile">) {
  return (
    <DashboardShell page="/profile" title="Candidate Profile">
      <Suspense fallback={<><ProfileHeading /><div className="content-state" role="status">Loading candidate profile…</div></>}>
        <ProfileSnapshot searchParams={searchParams} />
      </Suspense>
    </DashboardShell>
  );
}
