"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import { getSeekerBrief, type ScoutBrief } from "@/lib/scouts";
import {
  BriefSummary,
  DashboardChrome,
  PromiseBanner,
  StageLogList,
  StageStepper,
} from "./ScoutUi";

function TrackerBody({
  role,
  briefId,
}: {
  role: "seeker" | "student";
  briefId: string;
}) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [brief, setBrief] = useState<ScoutBrief | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setBrief(await getSeekerBrief(briefId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tracker.");
    }
  }, [briefId]);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <DashboardChrome title="Brief tracker" onLogout={() => void onLogout()}>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Live progress for your scout-assisted search.
      </p>
      {user ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
      <PromiseBanner />
      {error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      {brief ? (
        <>
          <StageStepper current={brief.current_stage} />
          <BriefSummary brief={brief} />
          <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
            Scout notes
          </h2>
          <StageLogList brief={brief} />
        </>
      ) : !error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading…
        </p>
      ) : null}
      <div className="mt-10 flex flex-wrap gap-3">
        <button
          type="button"
          onClick={() => void refresh()}
          className="rounded border border-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          Refresh
        </button>
        <Link
          href={`/dashboard/${role}`}
          className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-white"
        >
          Back to dashboard
        </Link>
      </div>
    </DashboardChrome>
  );
}

export function BriefTrackerPage({
  role,
  briefId,
}: {
  role: "seeker" | "student";
  briefId: string;
}) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <TrackerBody role={role} briefId={briefId} />
    </RequireAuth>
  );
}
