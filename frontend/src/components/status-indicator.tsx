export type StatusTone = "positive" | "warning" | "neutral";

export function StatusIndicator({ label, tone }: { label: string; tone: StatusTone }) {
  return (
    <span className={`status-pill status-${tone}`}>
      <span aria-hidden="true" className="status-dot" />
      {label}
    </span>
  );
}
