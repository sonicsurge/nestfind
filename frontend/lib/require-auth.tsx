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

    function redirectToLogin(_reason: "no-token" | "wrong-role" | "fetchMe-fail"): void {
      const pathname = typeof window !== "undefined" ? window.location.pathname : "";
      const search = typeof window !== "undefined" ? window.location.search : "";
      const next = `${pathname}${search}`;
      const loginUrl =
        next && !next.startsWith("/login")
          ? `/login?next=${encodeURIComponent(next)}`
          : "/login";
      // Hard navigation → page-mode login (avoids intercept overlay over "Checking session…").
      window.location.replace(loginUrl);
    }

    async function verify() {
      const token = getAccessToken();
      if (!token) {
        redirectToLogin("no-token");
        return;
      }
      try {
        const me = await fetchMe(token);
        if (cancelled) return;
        if (roles && !roles.includes(me.role)) {
          redirectToLogin("wrong-role");
          return;
        }
        setUser(me);
        setReady(true);
      } catch {
        clearAuth();
        if (!cancelled) {
          redirectToLogin("fetchMe-fail");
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
