"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import {
  clearAuth,
  dashboardPathForRole,
  getAccessToken,
  getStoredUser,
  type AuthUser,
} from "@/lib/auth";

export function PublicHeader() {
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    if (getAccessToken()) {
      setUser(getStoredUser());
    }
  }, []);

  function handleLogout() {
    clearAuth();
    setUser(null);
  }

  return (
    <header className="border-b border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_85%,white)]/80 backdrop-blur-sm">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link
          href="/"
          className="font-[family-name:var(--font-display)] text-xl tracking-tight text-[var(--foreground)]"
        >
          Nestfind
        </Link>
        <nav className="flex flex-wrap items-center justify-end gap-3 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <Link href="/browse/student" className="hover:text-[var(--accent)]">
            Browse
          </Link>
          <Link href="/dashboard/poster" className="hover:text-[var(--accent)]">
            For posters
          </Link>
          {user ? (
            <>
              <Link
                href={dashboardPathForRole(user.role)}
                className="hover:text-[var(--accent)]"
              >
                Dashboard
              </Link>
              <button
                type="button"
                onClick={handleLogout}
                className="hover:text-[var(--accent)]"
              >
                Log out
              </button>
            </>
          ) : (
            <>
              <Link href="/login" className="hover:text-[var(--accent)]">
                Log in
              </Link>
              <Link
                href="/register"
                className="rounded bg-[var(--accent)] px-3 py-1.5 text-white"
              >
                Sign up
              </Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}

export function PublicFooter() {
  return (
    <footer className="mt-auto border-t border-[color-mix(in_srgb,var(--accent)_18%,transparent)]">
      <div className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
        <p className="font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
          Every listing comes from a verified poster. If anyone asks you for money
          before a viewing, that breaks our rules. Report it in one tap.
        </p>
        <nav className="mt-4 flex flex-wrap gap-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <Link href="/terms" className="hover:text-[var(--accent)]">
            Terms
          </Link>
          <Link href="/privacy" className="hover:text-[var(--accent)]">
            Privacy
          </Link>
          <Link
            href="/verification-disclaimer"
            className="hover:text-[var(--accent)]"
          >
            Verification disclaimer
          </Link>
        </nav>
      </div>
    </footer>
  );
}
