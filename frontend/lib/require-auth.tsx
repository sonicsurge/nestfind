"use client";

import { useRouter } from "next/navigation";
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
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [ready, setReady] = useState(false);
  const rolesKey = allowedRoles?.join(",") ?? "";

  useEffect(() => {
    let cancelled = false;
    const roles = rolesKey ? (rolesKey.split(",") as Role[]) : undefined;

    async function verify() {
      const token = getAccessToken();
      if (!token) {
        router.replace("/login");
        return;
      }
      try {
        const me = await fetchMe(token);
        if (cancelled) return;
        if (roles && !roles.includes(me.role)) {
          router.replace("/login");
          return;
        }
        setUser(me);
        setReady(true);
      } catch {
        clearAuth();
        if (!cancelled) router.replace("/login");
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
  }, [rolesKey, router]);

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
