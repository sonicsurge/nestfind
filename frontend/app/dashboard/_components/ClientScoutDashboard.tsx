"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import {
  DashboardHubShell,
  type DashboardHubMode,
} from "@/app/dashboard/_components/DashboardHubShell";
import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import { listSeekerBriefs, type ScoutBrief } from "@/lib/scouts";
import { PromiseBanner } from "../_components/ScoutUi";

function ClientDashboardBody({
  title,
  role,
  mode = "page",
}: {
  title: string;
  role: "seeker" | "student";
  mode?: DashboardHubMode;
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
    <DashboardHubShell
      title={title}
      description="Submit a housing brief and track your scout-assisted search."
      mode={mode}
      headerAction={
        <button
          type="button"
          onClick={() => void onLogout()}
          className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
        >
          Log out
        </button>
      }
    >
      {user ? (
        <p className="font-[family-name:var(--font-sans)] text-sm">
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
    </DashboardHubShell>
  );
}

export function ClientScoutDashboard({
  title,
  role,
  mode = "page",
}: {
  title: string;
  role: "seeker" | "student";
  mode?: DashboardHubMode;
}) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <ClientDashboardBody title={title} role={role} mode={mode} />
    </RequireAuth>
  );
}
