"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import { listSeekerBriefs, type ScoutBrief } from "@/lib/scouts";
import { DashboardChrome, PromiseBanner } from "../_components/ScoutUi";

function ClientDashboardBody({
  title,
  role,
}: {
  title: string;
  role: "seeker" | "student";
}) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [briefs, setBriefs] = useState<ScoutBrief[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setBriefs(await listSeekerBriefs());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load briefs.");
    }
  }, []);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <DashboardChrome title={title} onLogout={() => void onLogout()}>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Submit a housing brief and track your scout-assisted search.
      </p>
      {user ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
      <PromiseBanner />
      <div className="mt-8">
        <Link
          href={`/dashboard/${role}/briefs/new`}
          className="inline-flex rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white"
        >
          New housing brief
        </Link>
      </div>
      {error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
        Your briefs
      </h2>
      {briefs.length === 0 && !error ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          No briefs yet.
        </p>
      ) : (
        <ul className="mt-4 space-y-3 font-[family-name:var(--font-sans)] text-sm">
          {briefs.map((b) => (
            <li key={b.id}>
              <Link
                href={`/dashboard/${role}/briefs/${b.id}`}
                className="block rounded border border-[var(--muted)]/25 px-4 py-3 hover:border-[var(--accent)]"
              >
                <span className="font-medium capitalize">{b.current_stage}</span>
                <span className="mt-1 block text-[var(--muted)]">
                  KSh {b.budget_min_ksh.toLocaleString()}–
                  {b.budget_max_ksh.toLocaleString()} · {b.preferred_areas}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </DashboardChrome>
  );
}

export function ClientScoutDashboard({
  title,
  role,
}: {
  title: string;
  role: "seeker" | "student";
}) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <ClientDashboardBody title={title} role={role} />
    </RequireAuth>
  );
}
