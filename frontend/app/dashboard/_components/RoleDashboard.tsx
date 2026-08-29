"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";

function DashboardBody({
  title,
  role,
}: {
  title: string;
  role: AuthUser["role"];
}) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
  }, []);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-lg flex-col px-6 py-12">
      <div className="flex items-center justify-between gap-4">
        <Link
          href="/"
          className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]"
        >
          Nestfind
        </Link>
        <button
          type="button"
          onClick={() => void onLogout()}
          className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
        >
          Log out
        </button>
      </div>
      <h1 className="mt-10 font-[family-name:var(--font-display)] text-3xl">{title}</h1>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Placeholder dashboard for <strong>{role}</strong> accounts. Product tools
        arrive in later PRs.
      </p>
      {user ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
    </main>
  );
}

export function RoleDashboard({
  title,
  role,
}: {
  title: string;
  role: AuthUser["role"];
}) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <DashboardBody title={title} role={role} />
    </RequireAuth>
  );
}
