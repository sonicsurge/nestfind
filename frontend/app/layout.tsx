/**
 * PR-9.52 — Force dynamic rendering for all routes matched by middleware.
 *
 * Next.js only injects the per-request nonce onto inline bootstrap scripts
 * when the route is rendered dynamically (server-rendered on demand), because
 * static prerendering bakes the HTML at build time before any request nonce
 * exists.
 *
 * Trade-off (recorded in ADR-010): HTML routes lose the static prerender
 * cache. Bundle files (/_next/static/) and the Next image CDN
 * (/_next/image) are excluded from the middleware and are still served
 * statically from the CDN edge or Nginx cache.
 *
 * "force-dynamic" is equivalent to calling `headers()` or `cookies()` in
 * every layout, but it makes the intent explicit and applies at the root
 * so sub-layouts do not need their own annotation.
 */
export const dynamic = "force-dynamic";

import type { Metadata } from "next";
import { Fraunces, Source_Sans_3 } from "next/font/google";
import "./globals.css";

const display = Fraunces({
  variable: "--font-display",
  subsets: ["latin"],
});

const sans = Source_Sans_3({
  variable: "--font-sans",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: "Nestfind",
  description: "Student housing near Kenyan universities",
};

export default function RootLayout({
  children,
  modal,
}: Readonly<{
  children: React.ReactNode;
  modal: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${display.variable} ${sans.variable} antialiased`}>
        {children}
        {modal}
      </body>
    </html>
  );
}
