"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  assignScout,
  clearCommissionAmount,
  confirmLease,
  listAdminBriefs,
  listAdminScouts,
  markCommissionPaid,
  markServiceFeePaid,
  overrideCompleteViewing,
  quoteServiceFee,
  reverseCommissionPaid,
  reverseLease,
  reverseServiceFeePaid,
  setCommissionAmount,
  type AdminScoutBrief,
  type ScoutUser,
} from "@/lib/scouts";
import { DashboardChrome } from "../_components/ScoutUi";
import { AdminNav } from "./_components/AdminNav";

function needsAssign(brief: AdminScoutBrief): boolean {
  return !brief.assigned_scout_email;
}

function AdminDashboardBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [allBriefs, setAllBriefs] = useState<AdminScoutBrief[]>([]);
  const [scouts, setScouts] = useState<ScoutUser[]>([]);
  const [assignments, setAssignments] = useState<Record<string, string>>({});
  const [feeQuotes, setFeeQuotes] = useState<Record<string, string>>({});
  const [commissions, setCommissions] = useState<Record<string, string>>({});
  const [financialReasons, setFinancialReasons] = useState<
    Record<string, string>
  >({});
  const [overrideReasons, setOverrideReasons] = useState<
    Record<string, string>
  >({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const orderedBriefs = [
    ...allBriefs.filter(needsAssign),
    ...allBriefs.filter((b) => !needsAssign(b)),
  ];

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const [all, s] = await Promise.all([
        listAdminBriefs(),
        listAdminScouts(),
      ]);
      setAllBriefs(all);
      setScouts(s);
      setAssignments((prev) => {
        const next = { ...prev };
        for (const brief of all) {
          if (needsAssign(brief) && !next[brief.id] && s[0]) {
            next[brief.id] = s[0].id;
          }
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
      setError(
        err instanceof Error ? err.message : "Could not load admin data.",
      );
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

  function financialReason(briefId: string): string | null {
    const reason = (financialReasons[briefId] ?? "").trim();
    if (reason.length < 10) {
      setError(
        "Give a detailed reason of at least 10 characters before changing financial records.",
      );
      return null;
    }
    return reason;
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
    const reason = financialReason(briefId);
    if (!reason) return;
    setError(null);
    try {
      if (confirmed) await confirmLease(briefId, reason);
      else await reverseLease(briefId, reason);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    }
  }

  async function onMarkFeePaid(briefId: string, paid: boolean) {
    const reason = financialReason(briefId);
    if (!reason) return;
    setError(null);
    try {
      if (paid) await markServiceFeePaid(briefId, reason);
      else await reverseServiceFeePaid(briefId, reason);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fee update failed.");
    }
  }

  async function onSaveFeeQuote(briefId: string) {
    const raw = (feeQuotes[briefId] ?? "").trim();
    const value = Number(raw);
    if (!Number.isFinite(value) || value < 0) {
      setError("Fee quote must be a non-negative number.");
      return;
    }
    const reason = financialReason(briefId);
    if (!reason) return;
    setError(null);
    setMessage(null);
    try {
      await quoteServiceFee(briefId, value, reason);
      setMessage("Service fee quote saved (manual / offline).");
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not save fee quote.",
      );
    }
  }

  async function onSaveCommission(briefId: string) {
    const raw = (commissions[briefId] ?? "").trim();
    const reason = financialReason(briefId);
    if (!reason) return;
    setError(null);
    setMessage(null);
    try {
      if (raw === "") {
        await clearCommissionAmount(briefId, reason);
        setMessage("Commission amount cleared.");
      } else {
        const value = Number(raw);
        if (!Number.isFinite(value) || value <= 0) {
          setError("Commission amount must be a positive number.");
          return;
        }
        await setCommissionAmount(briefId, value, reason);
        setMessage("Commission amount saved (manual — no M-Pesa STK).");
      }
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not save commission.",
      );
    }
  }

  async function onMarkCommissionPaid(briefId: string, paid: boolean) {
    const reason = financialReason(briefId);
    if (!reason) return;
    setError(null);
    try {
      if (paid) await markCommissionPaid(briefId, reason);
      else await reverseCommissionPaid(briefId, reason);
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Commission update failed.",
      );
    }
  }

  async function onOverrideViewing(briefId: string, viewingId: string) {
    const reason = (overrideReasons[viewingId] ?? "").trim();
    if (reason.length < 20) {
      setError(
        "Staff viewing completion override needs at least 20 characters.",
      );
      return;
    }
    setError(null);
    try {
      await overrideCompleteViewing(briefId, viewingId, reason);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Override failed.");
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <DashboardChrome
        title="Administrator Dashboard"
        onLogout={() => void onLogout()}
        showBrandBar={false}
      >
        <AdminNav />
        <div className="mt-3 max-w-2xl space-y-3 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <p>
            Assign scouts to new housing briefs, then track fees and landlord
            commission offline. No automated M-Pesa STK in v1.
          </p>
          <dl className="space-y-2">
            <div>
              <dt className="font-medium text-[var(--foreground)]">
                Housing briefs
              </dt>
              <dd>
                One list for the full offline workflow. Unassigned cards show
                Assign scout; every card has lease, service fee quote, and
                landlord commission. Mark fee paid requires a completed
                accompanied viewing. Staff may override viewing completion only
                after attendance.
              </dd>
            </div>
          </dl>
        </div>
        {user ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
            Signed in as <strong>{user.email}</strong>
          </p>
        ) : null}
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
          Housing briefs
        </h2>
        <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Mark offline payments only. No automated M-Pesa STK in v1.
        </p>
        {orderedBriefs.length === 0 ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No briefs yet.
          </p>
        ) : (
          <ul className="mt-4 space-y-4 font-[family-name:var(--font-sans)] text-sm">
            {orderedBriefs.map((b) => {
              const unassigned = needsAssign(b);
              return (
                <li
                  key={b.id}
                  className="rounded border border-[var(--muted)]/25 px-4 py-3"
                >
                  <p>
                    <strong>{b.client_email}</strong>
                    {" · "}
                    <span className="capitalize text-[var(--muted)]">
                      {b.current_stage}
                    </span>
                  </p>
                  <p className="mt-1 text-[var(--muted)]">
                    KSh {b.budget_min_ksh.toLocaleString()}–
                    {b.budget_max_ksh.toLocaleString()} · {b.preferred_areas}
                  </p>
                  <p className="mt-1 text-[var(--muted)]">
                    Scout: {b.assigned_scout_email ?? "—"}
                  </p>

                  {unassigned ? (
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
                  ) : null}

                  <label className="mt-3 flex max-w-xl flex-col gap-1">
                    <span className="text-xs text-[var(--muted)]">
                      Financial-change reason (recorded in the audit trail)
                    </span>
                    <textarea
                      required
                      minLength={10}
                      value={financialReasons[b.id] ?? ""}
                      onChange={(event) =>
                        setFinancialReasons((previous) => ({
                          ...previous,
                          [b.id]: event.target.value,
                        }))
                      }
                      className="min-h-20 rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1"
                    />
                  </label>

                  <div className="mt-3 flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => void onMarkLease(b.id, !b.lease_confirmed)}
                      className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
                    >
                      {b.lease_confirmed
                        ? "Clear lease confirmed"
                        : "Mark lease confirmed"}
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        void onMarkFeePaid(b.id, !b.service_fee_paid)
                      }
                      className="rounded border border-[var(--muted)]/40 px-3 py-1"
                    >
                      {b.service_fee_paid ? "Clear fee paid" : "Mark fee paid"}
                    </button>
                  </div>
                  {(b.viewings ?? [])
                    .filter((viewing) => viewing.status === "attended")
                    .map((viewing) => (
                      <div
                        key={viewing.id}
                        className="mt-3 flex max-w-xl flex-col gap-2 border-t border-[var(--muted)]/20 pt-3"
                      >
                        <p className="text-xs text-[var(--muted)]">
                          Attended viewing {viewing.id.slice(0, 8)} — staff
                          completion override
                        </p>
                        <textarea
                          minLength={20}
                          value={overrideReasons[viewing.id] ?? ""}
                          onChange={(event) =>
                            setOverrideReasons((previous) => ({
                              ...previous,
                              [viewing.id]: event.target.value,
                            }))
                          }
                          className="min-h-16 rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1 text-sm"
                          placeholder="Immutable reason (≥20 characters)"
                        />
                        <button
                          type="button"
                          onClick={() => void onOverrideViewing(b.id, viewing.id)}
                          className="w-fit rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
                        >
                          Override complete viewing
                        </button>
                      </div>
                    ))}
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
                      onClick={() =>
                        void onMarkCommissionPaid(b.id, !b.commission_paid)
                      }
                      className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
                    >
                      {b.commission_paid
                        ? "Clear commission paid"
                        : "Mark commission paid"}
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
        <Link
          href="/"
          className="mt-10 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
          Browse house listings by myself
        </Link>
      </DashboardChrome>
    </div>
  );
}

export default function AdminDashboardPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminDashboardBody />
    </RequireAuth>
  );
}
