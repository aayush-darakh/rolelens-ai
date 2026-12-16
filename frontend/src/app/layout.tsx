import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import "./globals.css";
import "./controls.css";
import "./career.css";
import "./assistant.css";
import "./insights.css";
import "./shell.css";
import "./core-pages.css";
import "./workspace-pages.css";

const geistSans = localFont({
  src: "./fonts/Geist-Variable.woff2",
  variable: "--font-geist-sans",
  weight: "100 900",
  fallback: ["system-ui", "sans-serif"],
});
const geistMono = localFont({
  src: "./fonts/GeistMono-Variable.woff2",
  variable: "--font-geist-mono",
  weight: "100 900",
  preload: false,
  adjustFontFallback: false,
  fallback: ["ui-monospace", "monospace"],
});
const instrumentSerif = localFont({
  src: "./fonts/InstrumentSerif-Regular.woff2",
  variable: "--font-instrument-serif",
  weight: "400",
  preload: false,
  adjustFontFallback: "Times New Roman",
  fallback: ["serif"],
});

export const metadata: Metadata = {
  title: "Overview | RoleLens AI",
  description: "RoleLens AI — Intelligent Career Discovery",
};

export const viewport: Viewport = { viewportFit: "cover", interactiveWidget: "resizes-content" };

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${geistSans.variable} ${geistMono.variable} ${instrumentSerif.variable}`} suppressHydrationWarning>
      <head>
        <meta name="color-scheme" content="light dark" />
        {/* The same-origin script reads the preference before any page content is painted. */}
        {/* eslint-disable-next-line @next/next/no-sync-scripts */}
        <script src="/appearance.js" blocking="render" />
      </head>
      <body>{children}</body>
    </html>
  );
}
