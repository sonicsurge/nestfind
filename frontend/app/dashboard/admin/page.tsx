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
import { AdminNav } from "./_components/AdminNav";

function AdminDashboardBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [unassigned, setUnassigned] = useState<ScoutBrief[]>([]);
  const [allBriefs, setAllBriefs] = useState<ScoutBrief[]>([]);
  const [scouts, setScouts] = useState<ScoutUser[]>([]);
  const [assignments, setAssignments] = useState<Record<string, string>>({});
  const [feeQuotes, setFeeQuotes] = useState<Record<string, string>>({});
  const [commissions, setCommissions] = useState<Record<string, string>>({});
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
      setFeeQuotes((prev) => {
        const next = { ...prev };
        for (const brief of all) {
          if (next[brief.id] === undefined) {
            next[brief.id] =
              brief.service_fee_quoted_ksh != null
                ? String(brief.service_fee_quoted_ksh)
                : "";
          }
        }
        return next;
      });
      setCommissions((prev) => {
        const next = { ...prev };
        for (const brief of all) {
          if (next[brief.id] === undefined) {
            next[brief.id] =
              brief.commission_amount_ksh != null
                ? String(brief.commission_amount_ksh)
                : "";
          }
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

  async function onSaveFeeQuote(briefId: string) {
    const raw = (feeQuotes[briefId] ?? "").trim();
    const value = raw === "" ? null : Number(raw);
    if (raw !== "" && (!Number.isFinite(value) || (value as number) < 0)) {
      setError("Fee quote must be a non-negative number.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      await patchAdminBrief(briefId, {
        service_fee_quoted_ksh: value,
      });
      setMessage("Service fee quote saved (manual / offline).");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save fee quote.");
    }
  }

  async function onSaveCommission(briefId: string) {
    const raw = (commissions[briefId] ?? "").trim();
    const value = raw === "" ? null : Number(raw);
    if (raw !== "" && (!Number.isFinite(value) || (value as number) < 0)) {
      setError("Commission amount must be a non-negative number.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      await patchAdminBrief(briefId, {
        commission_amount_ksh: value,
      });
      setMessage("Commission amount saved (manual — no M-Pesa STK).");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save commission.");
    }
  }

  async function onMarkCommissionPaid(briefId: string, paid: boolean) {
    setError(null);
    try {
      await patchAdminBrief(briefId, { commission_paid: paid });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Commission update failed.");
    }
  }

  return (
    <DashboardChrome title="Admin — scout briefs" onLogout={() => void onLogout()}>
      <AdminNav />
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Assign scouts, quote fees, confirm leases, and record commission offline.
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
        Fees &amp; commission
      </h2>
      <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Mark offline payments only. No automated M-Pesa STK in v1.
      </p>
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
            <div className="mt-3 flex flex-wrap items-end gap-2">
              <label className="flex flex-col gap-1">
                <span className="text-xs text-[var(--muted)]">
                  Service fee quote (KSh)
                </span>
                <input
                  type="number"
                  min={0}
                  className="w-32 rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1"
                  value={feeQuotes[b.id] ?? ""}
                  onChange={(e) =>
                    setFeeQuotes((prev) => ({
                      ...prev,
                      [b.id]: e.target.value,
                    }))
                  }
                />
              </label>
              <button
                type="button"
                onClick={() => void onSaveFeeQuote(b.id)}
                className="rounded border border-[var(--muted)]/40 px-3 py-1"
              >
                Save fee quote
              </button>
              <label className="flex flex-col gap-1">
                <span className="text-xs text-[var(--muted)]">
                  Commission amount (KSh)
                </span>
                <input
                  type="number"
                  min={0}
                  className="w-32 rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1"
                  value={commissions[b.id] ?? ""}
                  onChange={(e) =>
                    setCommissions((prev) => ({
                      ...prev,
                      [b.id]: e.target.value,
                    }))
                  }
                />
              </label>
              <button
                type="button"
                onClick={() => void onSaveCommission(b.id)}
                className="rounded border border-[var(--muted)]/40 px-3 py-1"
              >
                Save commission
              </button>
              <button
                type="button"
                onClick={() => void onMarkCommissionPaid(b.id, !b.commission_paid)}
                className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
              >
                {b.commission_paid
                  ? "Clear commission paid"
                  : "Mark commission paid"}
              </button>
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
