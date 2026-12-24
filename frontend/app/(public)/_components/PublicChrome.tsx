"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent,
} from "react";

import {
  AUTH_CHANGE_EVENT,
  dashboardPathForRole,
  ensureAuthCrossTabSync,
  getAccessToken,
  getStoredUser,
  hasSession,
  logout,
  revalidateSession,
  type AuthUser,
} from "@/lib/auth";

function BrowseMenu() {
  const [open, setOpen] = useState(false);
  const [hoverCapable, setHoverCapable] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const closeTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const menuId = useId();

  const clearCloseTimer = useCallback(() => {
    if (closeTimer.current) {
      clearTimeout(closeTimer.current);
      closeTimer.current = null;
    }
  }, []);

  const openMenu = useCallback(() => {
    clearCloseTimer();
    setOpen(true);
  }, [clearCloseTimer]);

  const scheduleClose = useCallback(() => {
    clearCloseTimer();
    closeTimer.current = setTimeout(() => setOpen(false), 120);
  }, [clearCloseTimer]);

  useEffect(() => {
    const media = window.matchMedia("(hover: hover) and (pointer: fine)");
    const sync = () => setHoverCapable(media.matches);
    sync();
    media.addEventListener("change", sync);
    return () => media.removeEventListener("change", sync);
  }, []);

  useEffect(() => {
    if (!open) return;

    function onPointerDown(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    function onKeyDown(event: globalThis.KeyboardEvent) {
      if (event.key === "Escape") {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  useEffect(() => {
    return () => clearCloseTimer();
  }, [clearCloseTimer]);

  function onTriggerKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key === "ArrowDown" || event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      openMenu();
    }
  }

  function onTriggerClick() {
    // Fine-pointer hover already opens on mouseenter; a following click must not
    // toggle closed. Touch / coarse pointers toggle on tap.
    if (hoverCapable) {
      openMenu();
      return;
    }
    setOpen((value) => !value);
  }

  return (
    <div
      ref={rootRef}
      className="relative"
      onMouseEnter={hoverCapable ? openMenu : undefined}
      onMouseLeave={hoverCapable ? scheduleClose : undefined}
    >
      <button
        type="button"
        className="hover:text-[var(--accent)]"
        aria-expanded={open}
        aria-haspopup="menu"
        aria-controls={menuId}
        onClick={onTriggerClick}
        onKeyDown={onTriggerKeyDown}
      >
        Browse
      </button>
      <div
        id={menuId}
        role="menu"
        aria-hidden={!open}
        className={[
          "absolute left-0 top-full z-50 mt-1 min-w-[10.5rem] origin-top rounded-lg border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-[color-mix(in_srgb,var(--background)_92%,white)] py-1 shadow-sm transition duration-150 ease-out",
          "motion-reduce:transition-none",
          open
            ? "pointer-events-auto translate-y-0 opacity-100"
            : "pointer-events-none -translate-y-1 opacity-0",
        ].join(" ")}
      >
        <Link
          role="menuitem"
          href="/browse/general"
          className="block px-3 py-2 text-[var(--foreground)] transition hover:bg-[color-mix(in_srgb,var(--accent)_10%,transparent)] hover:text-[var(--accent)]"
          onClick={() => setOpen(false)}
        >
          General
        </Link>
        <Link
          role="menuitem"
          href="/browse/student"
          className="block px-3 py-2 text-[var(--foreground)] transition hover:bg-[color-mix(in_srgb,var(--accent)_10%,transparent)] hover:text-[var(--accent)]"
          onClick={() => setOpen(false)}
        >
          As a Student
        </Link>
      </div>
    </div>
  );
}

export function PublicHeader() {
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    ensureAuthCrossTabSync();
    function syncUser() {
      setUser(getAccessToken() ? getStoredUser() : null);
    }
    syncUser();
    // Re-sync on auth writes and on history back (hub Close) so soft-nav
    // does not restore a stale logged-out header while the session remains.
    window.addEventListener(AUTH_CHANGE_EVENT, syncUser);
    window.addEventListener("popstate", syncUser);
    // A new tab has the session cookies, but does not know the user yet.
    if (!getStoredUser() && hasSession()) void revalidateSession();
    return () => {
      window.removeEventListener(AUTH_CHANGE_EVENT, syncUser);
      window.removeEventListener("popstate", syncUser);
    };
  }, []);

  function handleLogout() {
    void logout();
  }

  return (
    <header className="relative z-50 border-b border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_85%,white)]/80 backdrop-blur-sm">
      <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
        <Link
          href="/"
          className="font-[family-name:var(--font-display)] text-xl tracking-tight text-[var(--foreground)]"
        >
          Nestfind
        </Link>
        <nav className="flex flex-wrap items-center justify-end gap-3 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <BrowseMenu />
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
