"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import {
  listAdminReports,
  resolveAdminReport,
  type ListingReport,
  type ReportStatus,
} from "@/lib/browse";
import { RequireAuth } from "@/lib/require-auth";
import { DashboardChrome } from "../../_components/ScoutUi";
import { AdminNav } from "../_components/AdminNav";

function reasonLabel(reason: string): string {
  switch (reason) {
    case "pay_before_viewing":
      return "Pay before viewing";
    case "fake_listing":
      return "Fake listing";
    case "other":
      return "Other";
    default:
      return reason;
  }
}

function AdminReportsBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [reports, setReports] = useState<ListingReport[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [reasons, setReasons] = useState<Record<string, string>>({});

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setReports(await listAdminReports("open"));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load reports.");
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

  async function onResolve(id: string, status: Exclude<ReportStatus, "open">) {
    const reason = (reasons[id] ?? "").trim();
    if (reason.length < 10) {
      setError(
        "Give a reason of at least 10 characters before enforcing a report.",
      );
      return;
    }
    setError(null);
    setMessage(null);
    try {
      await resolveAdminReport(id, status, reason);
      setMessage(`Report marked ${status.replace("_", " ")}.`);
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <DashboardChrome
        title="Admin — reports inbox"
        onLogout={() => void onLogout()}
        showBrandBar={false}
      >
        <AdminNav />
        <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Open listing reports from seekers. Record a reason before warning,
          taking down, or dismissing a report.
        </p>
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
          Open reports
        </h2>
        {reports.length === 0 ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No open reports.
          </p>
        ) : (
          <ul className="mt-4 space-y-4 font-[family-name:var(--font-sans)] text-sm">
            {reports.map((report) => (
              <li
                key={report.id}
                className="rounded border border-[var(--muted)]/25 px-4 py-3"
              >
                <p>
                  <strong>{report.listing_title ?? report.listing_id}</strong>
                  {report.subject_erased ? (
                    <span className="ml-2 rounded border border-[var(--muted)]/40 px-2 py-0.5 text-xs text-[var(--muted)]">
                      Subject erased
                    </span>
                  ) : null}
                </p>
                <p className="mt-1 text-[var(--muted)]">
                  {reasonLabel(report.reason)} · reported by{" "}
                  {report.reporter_email ?? report.reporter_id}
                </p>
                {report.details ? (
                  <p className="mt-2">{report.details}</p>
                ) : null}
                {report.prior_enforcement.length > 0 ? (
                  <p className="mt-2 text-xs text-[var(--muted)]">
                    Prior poster enforcement (review context only):{" "}
                    {report.prior_enforcement
                      .map(
                        (event) =>
                          `${event.action.replace("_", " ")} · ${new Date(event.created_at).toLocaleDateString()}`,
                      )
                      .join("; ")}
                  </p>
                ) : null}
                <label className="mt-3 flex max-w-xl flex-col gap-1 text-xs text-[var(--muted)]">
                  Enforcement reason
                  <textarea
                    required
                    minLength={10}
                    value={reasons[report.id] ?? ""}
                    onChange={(event) =>
                      setReasons((previous) => ({
                        ...previous,
                        [report.id]: event.target.value,
                      }))
                    }
                    className="min-h-20 rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1 text-sm text-[var(--foreground)]"
                  />
                </label>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => void onResolve(report.id, "warned")}
                    className="rounded bg-[var(--accent)] px-3 py-1 text-white"
                  >
                    Warn poster
                  </button>
                  <button
                    type="button"
                    onClick={() => void onResolve(report.id, "taken_down")}
                    className="rounded bg-red-700 px-3 py-1 text-white"
                  >
                    Take down listing
                  </button>
                  <button
                    type="button"
                    onClick={() => void onResolve(report.id, "dismissed")}
                    className="rounded border border-[var(--muted)]/40 px-3 py-1"
                  >
                    Dismiss
                  </button>
                  <Link
                    href={`/listings/${report.listing_id}`}
                    className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
                  >
                    View listing
                  </Link>
                </div>
              </li>
            ))}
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

export default function AdminReportsPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminReportsBody />
    </RequireAuth>
  );
}
