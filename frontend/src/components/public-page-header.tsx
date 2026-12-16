import { AppearanceSelector } from "@/components/appearance-selector";
import { WorkspaceBrand } from "@/components/sidebar";

export function PublicPageHeader() {
  return (
    <header className="public-page-header">
      <WorkspaceBrand home="/" />
      <AppearanceSelector />
    </header>
  );
}
