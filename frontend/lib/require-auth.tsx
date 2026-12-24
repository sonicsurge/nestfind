"use client";

import { useEffect, useState, type ReactNode } from "react";

import {
  AUTH_CHANGE_EVENT,
  clearAuth,
  dashboardPathForRole,
  ensureAuthCrossTabSync,
  fetchMe,
  getStoredUser,
  OPEN_LOGIN_STORAGE_KEY,
  storeAuth,
  type AuthUser,
  type Role,
} from "@/lib/auth";
import { protectedRestoreAction } from "@/lib/protected-history-policy.mjs";

type Props = {
  children: ReactNode;
  allowedRoles?: Role[];
};

export function RequireAuth({ children, allowedRoles }: Props) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);
  const rolesKey = allowedRoles?.join(",") ?? "";

  useEffect(() => {
    let cancelled = false;
    /** The person whose page is on screen. */
    let shown: AuthUser | null = null;
    const roles = rolesKey ? (rolesKey.split(",") as Role[]) : undefined;

    function redirectAway(
      reason: "wrong-role" | "fetchMe-fail",
      detail?: { role?: Role; roles?: Role[] },
    ): void {
      const pathname = typeof window !== "undefined" ? window.location.pathname : "";
      const search = typeof window !== "undefined" ? window.location.search : "";
      const next = `${pathname}${search}`;
      const onPosterPath =
        pathname === "/dashboard/poster" ||
        pathname.startsWith("/dashboard/poster/");
      // Wrong role on poster routes → register-as-poster (breaks seeker↔poster login loop).
      // Other wrong-role cases → that role's own dashboard (never login?next=forbidden path).
      let dest: string;
      if (reason === "wrong-role" && onPosterPath) {
        dest = `/register?role=poster&next=${encodeURIComponent(next || "/dashboard/poster")}`;
      } else if (reason === "wrong-role" && detail?.role) {
        dest = dashboardPathForRole(detail.role);
      } else {
        // Hard-nav to landing, then soft-open login overlay (real home behind modal).
        // Direct `/login` hard-load uses a blank page-mode stub — avoid that for expiry.
        const loginNext =
          next && !next.startsWith("/login") && !next.startsWith("/register")
            ? next
            : null;
        try {
          sessionStorage.setItem(
            OPEN_LOGIN_STORAGE_KEY,
            JSON.stringify({ next: loginNext }),
          );
        } catch {
          /* private mode / quota — fall through to hard /login */
        }
        dest = "/";
        if (
          typeof sessionStorage === "undefined" ||
          sessionStorage.getItem(OPEN_LOGIN_STORAGE_KEY) === null
        ) {
          dest = loginNext
            ? `/login?next=${encodeURIComponent(loginNext)}`
            : "/login";
        }
      }
      // Hard navigation → landing (or /login fallback). Avoids overlay over "Checking session…".
      window.location.replace(dest);
    }

    ensureAuthCrossTabSync();

    async function verify() {
      try {
        const me = await fetchMe();
        if (cancelled) return;
        if (roles && !roles.includes(me.role)) {
          redirectAway("wrong-role", { role: me.role, roles });
          return;
        }
        storeAuth({ user: me });
        shown = me;
        setUser(me);
        setReady(true);
      } catch {
        // Do not clear the session after unmount — a racing fetchMe failure
        // would log the user out when navigating from a dashboard to a public page.
        if (cancelled) return;
        clearAuth();
        redirectAway("fetchMe-fail");
      }
    }

    void verify();

    function conceal() {
      shown = null;
      setUser(null);
      setReady(false);
    }

    /** Another tab signed out, or signed in as someone else. */
    function onAuthChange() {
      const now = getStoredUser();
      if (!shown || now?.id === shown.id) return;
      conceal();
      const action = protectedRestoreAction({ type: "logout" });
      if (now) void verify();
      else if (action.navigate) window.location.replace(action.navigate);
    }

    function concealForRestore(kind: "pageshow" | "popstate", persisted = false) {
      const action = protectedRestoreAction({ type: kind, persisted });
      if (!action.conceal) return;
      conceal();
      if (action.clearSession) clearAuth();
      void verify();
    }

    const onPageShow = (event: PageTransitionEvent) => {
      concealForRestore("pageshow", event.persisted);
    };
    const onPopState = () => {
      concealForRestore("popstate");
    };
    window.addEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    window.addEventListener("pageshow", onPageShow);
    window.addEventListener("popstate", onPopState);

    return () => {
      cancelled = true;
      window.removeEventListener(AUTH_CHANGE_EVENT, onAuthChange);
      window.removeEventListener("pageshow", onPageShow);
      window.removeEventListener("popstate", onPopState);
    };
  }, [rolesKey]);

  if (!ready || !user) {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <p className="font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Checking session…
        </p>
      </main>
    );
  }

  return <>{children}</>;
}
