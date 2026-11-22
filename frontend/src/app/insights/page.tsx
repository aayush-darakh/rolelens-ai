import type { Metadata } from "next";
import { headers } from "next/headers";
import { Suspense } from "react";
import { DashboardShell } from "@/components/dashboard-shell";
import { EvaluationDashboard } from "@/components/insights/evaluation-dashboard";
import { RefreshStatus } from "@/components/refresh-status";
import { getBackendJson } from "@/lib/backend";
import { evaluationState, isEvaluationReport } from "@/lib/evaluation-report";
import { isLocalRequest } from "@/lib/local-demo";

export const metadata: Metadata = { title: "Evaluation / Insights | RoleLens AI" };

async function StoredReport() {
  const state = evaluationState(await getBackendJson("/api/evaluation/report", isEvaluationReport));
  if (state.kind === "ready") return <EvaluationDashboard report={state.report} />;
  return (
    <section className={`content-state${state.kind === "error" ? " content-state-error" : ""}`} role={state.kind === "error" ? "alert" : "status"}>
      <h2 className="section-title">{state.title}</h2><p>{state.message}</p>
    </section>
  );
}

export default async function InsightsPage() {
  const local = isLocalRequest(await headers());

  return (
    <DashboardShell page="/insights" title="Evaluation / Insights">
      <div className="page-heading">
        <div><h1>Evaluation / Insights</h1><p>Compare retrieval quality and mandatory filtering on the RoleLens synthetic catalog.</p></div>
        {local && <RefreshStatus label="Refresh report" pendingLabel="Refreshing report…" />}
      </div>
      {local ? <Suspense fallback={<p className="content-state" role="status">Loading the stored benchmark report…</p>}>
        <StoredReport />
      </Suspense> : <div className="content-state" role="alert">Evaluation reports are available only in the local demo.</div>}
    </DashboardShell>
  );
}
