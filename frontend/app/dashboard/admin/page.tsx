"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  assignScout,
  listAdminBriefs,
  listAdminScouts,
  listUnassignedBriefs,
  patchAdminBrief,
  type ScoutBrief,
  type ScoutUser,
} from "@/lib/scouts";
import { DashboardChrome, PromiseBanner } from "../_components/ScoutUi";

function AdminDashboardBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [unassigned, setUnassigned] = useState<ScoutBrief[]>([]);
  const [allBriefs, setAllBriefs] = useState<ScoutBrief[]>([]);
  const [scouts, setScouts] = useState<ScoutUser[]>([]);
  const [assignments, setAssignments] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const [u, all, s] = await Promise.all([
        listUnassignedBriefs(),
        listAdminBriefs(),
        listAdminScouts(),
      ]);
      setUnassigned(u);
      setAllBriefs(all);
      setScouts(s);
      setAssignments((prev) => {
        const next = { ...prev };
        for (const brief of u) {
          if (!next[brief.id] && s[0]) next[brief.id] = s[0].id;
        }
        return next;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load admin data.");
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

  async function onAssign(briefId: string) {
    const scoutId = assignments[briefId];
    if (!scoutId) {
      setError("Select a scout first.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      await assignScout(briefId, scoutId);
      setMessage("Scout assigned.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Assign failed.");
    }
  }

  async function onMarkLease(briefId: string, confirmed: boolean) {
    setError(null);
    try {
      await patchAdminBrief(briefId, { lease_confirmed: confirmed });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    }
  }

  async function onMarkFeePaid(briefId: string, paid: boolean) {
    setError(null);
    try {
      await patchAdminBrief(briefId, { service_fee_paid: paid });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fee update failed.");
    }
  }

  return (
    <DashboardChrome title="Admin — scout briefs" onLogout={() => void onLogout()}>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Assign scouts to new briefs and mark lease confirmation.
      </p>
      {user ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
      <PromiseBanner audience="scout" />
      {error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      {message ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]">
          {message}
        </p>
      ) : null}

      <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
        Unassigned queue
      </h2>
      {unassigned.length === 0 ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          No unassigned briefs.
        </p>
      ) : (
        <ul className="mt-4 space-y-4 font-[family-name:var(--font-sans)] text-sm">
          {unassigned.map((b) => (
            <li
              key={b.id}
              className="rounded border border-[var(--muted)]/25 px-4 py-3"
            >
              <p>
                <strong>{b.client_email}</strong>
              </p>
              <p className="mt-1 text-[var(--muted)]">
                KSh {b.budget_min_ksh.toLocaleString()}–
                {b.budget_max_ksh.toLocaleString()} · {b.preferred_areas}
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <select
                  className="rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1"
                  value={assignments[b.id] ?? ""}
                  onChange={(e) =>
                    setAssignments((prev) => ({
                      ...prev,
                      [b.id]: e.target.value,
                    }))
                  }
                >
                  {scouts.length === 0 ? (
                    <option value="">No scouts available</option>
                  ) : (
                    scouts.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.email}
                      </option>
                    ))
                  )}
                </select>
                <button
                  type="button"
                  onClick={() => void onAssign(b.id)}
                  className="rounded bg-[var(--accent)] px-3 py-1 text-white"
                >
                  Assign scout
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
        All briefs
      </h2>
      <ul className="mt-4 space-y-3 font-[family-name:var(--font-sans)] text-sm">
        {allBriefs.map((b) => (
          <li
            key={b.id}
            className="rounded border border-[var(--muted)]/25 px-4 py-3"
          >
            <p>
              <span className="capitalize">{b.current_stage}</span> ·{" "}
              {b.client_email}
            </p>
            <p className="mt-1 text-[var(--muted)]">
              Scout: {b.assigned_scout_email ?? "—"}
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => void onMarkLease(b.id, !b.lease_confirmed)}
                className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
              >
                {b.lease_confirmed ? "Clear lease confirmed" : "Mark lease confirmed"}
              </button>
              {b.payment_allowed ? (
                <button
                  type="button"
                  onClick={() => void onMarkFeePaid(b.id, !b.service_fee_paid)}
                  className="rounded border border-[var(--muted)]/40 px-3 py-1"
                >
                  {b.service_fee_paid ? "Clear fee paid" : "Mark fee paid"}
                </button>
              ) : (
                <span className="text-[var(--muted)]">
                  Fee paid locked until viewings
                </span>
              )}
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-10 font-[family-name:var(--font-sans)] text-sm">
        <Link href="/" className="text-[var(--accent)] underline">
          Home
        </Link>
      </p>
    </DashboardChrome>
  );
}

export default function AdminDashboardPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminDashboardBody />
    </RequireAuth>
  );
}
