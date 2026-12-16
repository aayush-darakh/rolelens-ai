import Link from "next/link";
import { PublicPageHeader } from "@/components/public-page-header";

export default function NotFound() {
  return <div className="public-page">
    <PublicPageHeader />
    <main className="detail-card privacy-document missing-page">
      <h1>Page not found</h1>
      <p className="muted-copy">Return to the workspace to continue.</p>
      <Link className="primary-link" href="/">Return to RoleLens</Link>
    </main>
  </div>;
}
