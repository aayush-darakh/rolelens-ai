const paths = {
  overview: "M4 4h16v16H4zM4 10h16M10 10v10",
  briefcase: "M4 8h16v12H4zM8 8V5h8v3M4 13h16M12 12v3",
  person: "M19 21v-2a5 5 0 0 0-5-5h-4a5 5 0 0 0-5 5v2M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z",
  chat: "M20 4H4v12h4v4l5-4h7zM8 9h8m-8 3h5",
  chart: "M4 4v16h16M8 15v1m4-6v6m4-10v10m4-6v6",
  api: "M4 5h16v14H4zM4 9h16M9 13l-2 2 2 2m6-4 2 2-2 2",
  database: "M20 6c0 1.7-3.6 3-8 3S4 7.7 4 6s3.6-3 8-3 8 1.3 8 3Zm0 0v12c0 1.7-3.6 3-8 3s-8-1.3-8-3V6m16 6c0 1.7-3.6 3-8 3s-8-1.3-8-3",
  bookmark: "M6 4h12v16l-6-4-6 4z",
  tracker: "M8 5H5v15h14V5h-3m-8-2h8v4H8zM9 13l2 2 4-4",
  more: "M5 12h.01M12 12h.01M19 12h.01",
  sidebar: "M3 5h18v14H3zM9 5v14m-3-9h.01m0 4h.01",
  search: "M16 16l4 4M18 11a7 7 0 1 1-14 0 7 7 0 0 1 14 0Z",
  chevron: "m6 9 6 6 6-6",
  sun: "M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5m-2.5 7a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0Z",
  moon: "M20.5 15.4A9 9 0 0 1 8.6 3.5 9 9 0 1 0 20.5 15.4Z",
  display: "M3 4h18v13H3zM8 21h8m-4-4v4",
  shield: "M12 3 4 6v5c0 5 3.5 8 8 10 4.5-2 8-5 8-10V6z",
  logout: "M10 4H4v16h6m-1-8h11m-4-4 4 4-4 4",
} as const;

export type IconName = keyof typeof paths;

export function Icon({ name }: { name: IconName }) {
  return (
    <svg aria-hidden="true" className="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
      strokeWidth={name === "more" ? 2.8 : 1.65} strokeLinecap="round" strokeLinejoin="round">
      <path d={paths[name]} />
    </svg>
  );
}
