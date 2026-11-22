import type { CandidateProfile, Recommendation, SearchResults } from "@/types/career";

type CompletedReply =
  | { kind: "search"; results: SearchResults }
  | { kind: "profile"; profile: CandidateProfile }
  | { kind: "explanation"; job: Recommendation }
  | { kind: "error"; message: string };

export type GuidedReply = CompletedReply | { kind: "pending"; message: string };
export type GuidedTurn = { id: number; action: string; reply: GuidedReply };

export function settleGuidedTurn(turns: GuidedTurn[], id: number, reply: CompletedReply): GuidedTurn[] {
  return turns.map((turn) => turn.id === id && turn.reply.kind === "pending" ? { ...turn, reply } : turn);
}

export function latestSelectableSearch(turns: GuidedTurn[]): number | undefined {
  return turns.findLast((turn) => turn.reply.kind === "search" && turn.reply.results.results.length > 0)?.id;
}

export function searchSummary(count: number): string {
  if (!count) return "No eligible recommendations found.";
  return `Found ${count} eligible ${count === 1 ? "recommendation" : "recommendations"} using your saved profile.`;
}
