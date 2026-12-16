import type { IconName } from "@/components/icon";

export type WorkspacePage = "/" | "/recommendations" | "/profile" | "/assistant" | "/insights"
  | "/account" | "/account/onboarding" | "/account/profile" | "/account/recommendations" | "/account/assistant"
  | "/account/saved" | "/account/applications" | "/account/privacy" | "/account/settings" | "/admin";

export type WorkspaceArea = {
  name: string;
  description: string;
  icon: IconName;
  href?: WorkspacePage;
};

type WorkspaceDestination = { href: WorkspacePage; name: string; shortName: string; icon: IconName };

const guestAreas = {
  recommendations: {
    name: "Job Recommendations",
    shortName: "Discover",
    description: "Discover roles ranked against your skills and job preferences.",
    icon: "briefcase",
    href: "/recommendations",
  },
  profile: {
    name: "Candidate Profile",
    shortName: "Profile",
    description: "View the skills, roles, and work preferences that shape your matches.",
    icon: "person",
    href: "/profile",
  },
  assistant: {
    name: "Career Assistant",
    shortName: "Assistant",
    description: "Use guided actions to search jobs, view your profile, and inspect a match.",
    icon: "chat",
    href: "/assistant",
  },
  insights: {
    name: "Evaluation / Insights",
    shortName: "Insights",
    description: "Compare measured retrieval quality and hard-constraint reliability.",
    icon: "chart",
    href: "/insights",
  },
} satisfies Record<string, WorkspaceArea & WorkspaceDestination>;

export const workspaceAreas = Object.values(guestAreas);

type WorkspaceNavigation = {
  role: "guest" | "candidate" | "admin";
  primary: readonly [WorkspaceDestination, ...WorkspaceDestination[]];
  more: readonly WorkspaceDestination[];
};

const guestNavigation: WorkspaceNavigation = {
  role: "guest",
  primary: [
    { href: "/", name: "Overview", shortName: "Overview", icon: "overview" },
    guestAreas.recommendations,
    guestAreas.assistant,
  ],
  more: [guestAreas.profile, guestAreas.insights],
};

const candidateNavigation: WorkspaceNavigation = {
  role: "candidate",
  primary: [
    { href: "/account", name: "Overview", shortName: "Overview", icon: "overview" },
    { ...guestAreas.recommendations, href: "/account/recommendations" },
    { ...guestAreas.assistant, href: "/account/assistant" },
  ],
  more: [
    { ...guestAreas.profile, href: "/account/profile" },
    { href: "/account/saved", name: "Saved Jobs", shortName: "Saved", icon: "bookmark" },
    { href: "/account/applications", name: "Application Tracker", shortName: "Tracker", icon: "tracker" },
  ],
};

const adminNavigation: WorkspaceNavigation = {
  role: "admin",
  primary: [{ href: "/admin", name: "Admin Dashboard", shortName: "Admin", icon: "overview" }],
  more: [],
};

export function getWorkspaceNavigation(page: WorkspacePage, accountRole?: "candidate" | "admin") {
  if (page === "/admin" || accountRole === "admin") return adminNavigation;
  if (page === "/account" || page.startsWith("/account/")) return candidateNavigation;
  return guestNavigation;
}

export function getWorkspaceCurrent(active: WorkspacePage, destination: WorkspacePage) {
  if (active === destination) return "page";
  if (active === "/account/onboarding" && destination === "/account/profile") return "location";
  return undefined;
}
