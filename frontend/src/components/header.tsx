export function Header({ page }: { page: string }) {
  return (
    <header className="topbar">
      <div className="topbar-content mx-auto flex items-center justify-between">
        <p className="breadcrumbs"><span>Workspace</span><span aria-hidden="true">/</span>{page}</p>
        <p className="environment-label">Local development</p>
      </div>
    </header>
  );
}
