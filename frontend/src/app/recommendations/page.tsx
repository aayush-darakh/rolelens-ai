import type { Metadata } from "next";
import { headers } from "next/headers";
import Link from "next/link";
import { DashboardShell } from "@/components/dashboard-shell";
import { RecommendationSearch } from "@/components/recommendation-search";
import { isLocalRequest } from "@/lib/local-demo";

export const metadata: Metadata = { title: "Job Recommendations | RoleLens AI" };

export default async function RecommendationsPage() {
  const local = isLocalRequest(await headers());
  return (
    <DashboardShell page="/recommendations" title="Job Recommendations">
      <div className="page-heading">
        <div><h1>Job Recommendations</h1><p>Search the demo catalog using your saved skills and mandatory requirements.</p></div>
        <Link className="secondary-link" href="/profile" prefetch={false}>View candidate profile</Link>
      </div>
      {local ? (
        <>
          <p className="demo-notice"><strong>Demo data</strong> — These are synthetic job listings, not active vacancies.</p>
          <p className="muted-copy mandatory-search-note">Saved hard constraints take precedence over the search query.</p>
          <RecommendationSearch />
        </>
      ) : <div className="content-state" role="alert">Recommendations are available only in the local demo.</div>}
    </DashboardShell>
  );
}
