"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  getCookieConsent,
  setCookieConsent,
  type CookieConsent,
} from "@/lib/cookie-consent";

export function CookieConsentBanner() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    setVisible(getCookieConsent() == null);
  }, []);

  function choose(choice: CookieConsent) {
    setCookieConsent(choice);
    setVisible(false);
  }

  if (!visible) return null;

  return (
    <div
      role="region"
      aria-label="Cookie consent"
      className="fixed inset-x-0 bottom-0 z-50 border-t border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-[var(--background)] px-4 py-4 shadow-[0_-8px_24px_rgba(0,0,0,0.08)] sm:px-6"
    >
      <div className="mx-auto flex max-w-5xl flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
          Nestfind uses essential cookies to keep you signed in. We may also use
          analytics cookies to understand how the site is used. Essential cookies
          stay on either way.{" "}
          <Link href="/privacy" className="text-[var(--accent)] underline">
            Privacy
          </Link>
        </p>
        <div className="flex shrink-0 gap-2">
          <button
            type="button"
            onClick={() => choose("rejected")}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_40%,transparent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)] transition hover:border-[var(--accent)]"
          >
            Reject
          </button>
          <button
            type="button"
            onClick={() => choose("accepted")}
            className="rounded bg-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-white"
          >
            Accept
          </button>
        </div>
      </div>
    </div>
  );
}
