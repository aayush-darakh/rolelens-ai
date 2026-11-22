export function TagList({ items, empty, tone = "neutral" }: {
  items?: string[];
  empty: string;
  tone?: "neutral" | "blue" | "green";
}) {
  if (!items?.length) return <p className="muted-copy">{empty}</p>;
  return (
    <ul className="tag-list">
      {items.map((item) => <li key={item} className={`value-tag value-tag-${tone}`}>{item}</li>)}
    </ul>
  );
}
