import type { IconName } from "@/components/icon";

export type WorkspacePage = "/" | "/recommendations" | "/profile" | "/assistant" | "/insights"
  | "/account" | "/account/onboarding" | "/account/profile" | "/account/recommendations" | "/account/assistant"
  | "/account/saved" | "/account/applications" | "/account/privacy" | "/admin";

export type WorkspaceArea = {
  name: string;
  description: string;
  icon: IconName;
  href?: WorkspacePage;
};

export const workspaceAreas: WorkspaceArea[] = [
  {
    name: "Job Recommendations",
    description: "Discover roles ranked against your skills and job preferences.",
    icon: "briefcase",
    href: "/recommendations",
  },
  {
    name: "Candidate Profile",
    description: "View the skills, roles, and work preferences that shape your matches.",
    icon: "person",
    href: "/profile",
  },
  {
    name: "Career Assistant",
    description: "Use guided actions to search jobs, view your profile, and inspect a match.",
    icon: "chat",
    href: "/assistant",
  },
  {
    name: "Evaluation / Insights",
    description: "Compare measured retrieval quality and hard-constraint reliability.",
    icon: "chart",
    href: "/insights",
  },
];
