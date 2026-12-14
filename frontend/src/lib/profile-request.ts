import { requestCareer } from "@/lib/career-client";

export function requestProfile<T>(path: "/api/profile" | "/api/profile/history" | "/api/candidate/profile" | "/api/candidate/history", init?: RequestInit) {
  return requestCareer<T>(path, "The dashboard could not complete the profile request. Try again.", init);
}
