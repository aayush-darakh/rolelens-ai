import Link from "next/link";
import { getCurrentAccount } from "@/lib/auth";
import { authConfig } from "@/lib/auth-policy";
import { publicDemo } from "@/lib/demo-access";

export async function Header({ page }: { page: string }) {
  const configured = authConfig();
  const account = configured ? await getCurrentAccount() : null;
  return (
    <header className="topbar">
      <div className="topbar-content mx-auto flex items-center justify-between">
        <p className="breadcrumbs"><span>Workspace</span><span aria-hidden="true">/</span>{page}</p>
        <div className="header-session">
          <p className="environment-label">{publicDemo() ? "Read-only demo" : "Local development"}</p>
          {configured && <Link href={account ? "/account" : "/sign-in"} prefetch={false}>
            {account ? "My account" : "Sign in"}
          </Link>}
        </div>
      </div>
    </header>
  );
}
