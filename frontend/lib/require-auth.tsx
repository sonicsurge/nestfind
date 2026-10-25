"use client";

import { useEffect, useState, type ReactNode } from "react";

import {
  clearAuth,
  dashboardPathForRole,
  fetchMe,
  getAccessToken,
  getStoredUser,
  OPEN_LOGIN_STORAGE_KEY,
  type AuthUser,
  type Role,
} from "@/lib/auth";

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
    const roles = rolesKey ? (rolesKey.split(",") as Role[]) : undefined;

    function redirectAway(
      reason: "no-token" | "wrong-role" | "fetchMe-fail",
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

    async function verify() {
      const token = getAccessToken();
      if (!token) {
        redirectAway("no-token");
        return;
      }
      try {
        const me = await fetchMe(token);
        if (cancelled) return;
        if (roles && !roles.includes(me.role)) {
          redirectAway("wrong-role", { role: me.role, roles });
          return;
        }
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

    const cached = getStoredUser();
    if (cached && (!roles || roles.includes(cached.role))) {
      setUser(cached);
      setReady(true);
    }
    void verify();

    return () => {
      cancelled = true;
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
