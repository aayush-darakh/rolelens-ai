import type { Metadata } from "next";
import "./globals.css";
import "./career.css";
import "./assistant.css";
import "./insights.css";

export const metadata: Metadata = {
  title: "Overview | RoleLens AI",
  description: "RoleLens AI — Intelligent Career Discovery",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
