export type IconName = "overview" | "briefcase" | "person" | "chat" | "chart" | "api" | "database";

export function Icon({ name }: { name: IconName }) {
  return <span aria-hidden="true" className={`icon icon-${name}`} />;
}
