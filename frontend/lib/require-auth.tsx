"use client";

import { useEffect, useState, type ReactNode } from "react";

import {
  clearAuth,
  fetchMe,
  getAccessToken,
  getStoredUser,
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

    function redirectAway(reason: "no-token" | "wrong-role" | "fetchMe-fail"): void {
      const pathname = typeof window !== "undefined" ? window.location.pathname : "";
      const search = typeof window !== "undefined" ? window.location.search : "";
      const next = `${pathname}${search}`;
      const onPosterPath = pathname === "/dashboard/poster" || pathname.startsWith("/dashboard/poster/");
      // Wrong role on poster routes → register-as-poster (breaks seeker↔poster login loop).
      const dest =
        reason === "wrong-role" && onPosterPath
          ? `/register?role=poster&next=${encodeURIComponent(next || "/dashboard/poster")}`
          : next && !next.startsWith("/login")
            ? `/login?next=${encodeURIComponent(next)}`
            : "/login";
      // Hard navigation → page-mode destination (avoids intercept overlay over "Checking session…").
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
          redirectAway("wrong-role");
          return;
        }
        setUser(me);
        setReady(true);
      } catch {
        clearAuth();
        if (!cancelled) {
          redirectAway("fetchMe-fail");
        }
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
