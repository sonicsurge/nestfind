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
import {
  listSeekerBriefs,
  SCOUT_STAGES,
  type ScoutBrief,
} from "@/lib/scouts";
import { PromiseBanner } from "../_components/ScoutUi";

const HUB_STEPS = SCOUT_STAGES.filter((s) => s.id !== "completed").map((s) => {
  const short: Record<string, string> = {
    brief: "Brief",
    scouting: "Scout",
    viewings: "View",
    negotiation: "Deal",
    documentation: "Docs",
  };
  return { id: s.id, label: short[s.id] ?? s.label, full: s.label };
});

function ScoutProcessStrip() {
  return (
    <ol
      aria-label="How scout-assisted search works"
      className="flex items-start justify-between gap-1 font-[family-name:var(--font-sans)]"
    >
      {HUB_STEPS.map((step, index) => (
        <li
          key={step.id}
          className="relative flex min-w-0 flex-1 flex-col items-center text-center"
        >
          {index < HUB_STEPS.length - 1 ? (
            <span
              aria-hidden
              className="absolute left-[calc(50%+0.7rem)] right-[calc(-50%+0.7rem)] top-[0.7rem] h-px bg-[color-mix(in_srgb,var(--accent)_35%,transparent)]"
            />
          ) : null}
          <span className="relative z-[1] flex size-6 items-center justify-center rounded-full bg-[var(--accent)] text-[0.65rem] font-medium text-white">
            {index + 1}
          </span>
          <span
            className="mt-1.5 max-w-full truncate text-[0.7rem] leading-tight text-[var(--foreground)]"
            title={step.full}
          >
            {step.label}
          </span>
        </li>
      ))}
    </ol>
  );
}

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
      description="A Nestfind scout finds and vets homes that match your brief, then helps with viewings, negotiation, and paperwork."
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
        <p className="sr-only">Signed in as {user.email}</p>
      ) : null}

      <ScoutProcessStrip />

      <PromiseBanner className="mt-4" />
      <div className="mt-4">
        <Link
          href={`/dashboard/${role}/briefs/new`}
          className="inline-flex rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-white"
        >
          New housing brief
        </Link>
      </div>
      {error ? (
        <p className="mt-3 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <h2 className="mt-5 font-[family-name:var(--font-display)] text-lg">
        Your briefs
      </h2>
      {briefs.length === 0 && !error ? (
        <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          No briefs yet.
        </p>
      ) : (
        <ul className="mt-2 space-y-2 font-[family-name:var(--font-sans)] text-sm">
          {briefs.map((b) => {
            const listingTitle =
              typeof b.must_haves?.listing_title === "string"
                ? b.must_haves.listing_title
                : null;
            return (
              <li key={b.id}>
                <Link
                  href={`/dashboard/${role}/briefs/${b.id}`}
                  className="block rounded border border-[var(--muted)]/25 px-3 py-2 hover:border-[var(--accent)]"
                >
                  <span className="font-medium capitalize">{b.current_stage}</span>
                  {listingTitle ? (
                    <span className="mt-0.5 block text-[var(--foreground)]">
                      {listingTitle}
                    </span>
                  ) : null}
                  <span className="mt-0.5 block text-[var(--muted)]">
                    KSh {b.budget_min_ksh.toLocaleString()}–
                    {b.budget_max_ksh.toLocaleString()} · {b.preferred_areas}
                  </span>
                  {b.assigned_scout_email ? (
                    <span className="mt-0.5 block text-[var(--muted)]">
                      Scout: {b.assigned_scout_email}
                    </span>
                  ) : (
                    <span className="mt-0.5 block text-[var(--muted)]">
                      Scout not assigned yet.
                    </span>
                  )}
                </Link>
              </li>
            );
          })}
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
