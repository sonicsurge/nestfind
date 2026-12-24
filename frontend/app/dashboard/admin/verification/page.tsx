"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, type AuthUser } from "@/lib/auth";
import {
  listPendingVerifications,
  type AdminVerificationApplication,
} from "@/lib/verification";
import { RequireAuth } from "@/lib/require-auth";
import { AdminNav } from "../_components/AdminNav";
import { formatMoment } from "@/lib/dates";

function AdminVerificationQueueBody() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [pending, setPending] = useState<AdminVerificationApplication[]>([]);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setPending(await listPendingVerifications());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load queue.");
    }
  }, []);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-12 pt-8 sm:px-6">
        <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">
          Admin — poster verification
        </h1>
        <AdminNav />
        <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Review identity documents. Approve grants Verified Poster; an approval
          letter on the application also grants student-verified.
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

        <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
          Pending applications
        </h2>
        {pending.length === 0 ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No applications pending review.
          </p>
        ) : (
          <ul className="mt-6 space-y-3 font-[family-name:var(--font-sans)] text-sm">
            {pending.map((app) => (
              <li key={app.id}>
                <Link
                  href={`/dashboard/admin/verification/${app.id}`}
                  className="block rounded-xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--background)_55%,white)] px-4 py-3 transition hover:border-[color-mix(in_srgb,var(--accent)_40%,transparent)] hover:shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="font-semibold text-[var(--foreground)]">
                      {app.poster_email}
                    </p>
                    {app.has_approval_letter ? (
                      <span className="rounded-full bg-[var(--accent)]/15 px-2.5 py-0.5 text-xs font-medium text-[var(--accent)]">
                        Has approval letter
                      </span>
                    ) : (
                      <span className="rounded-full bg-[var(--muted)]/15 px-2.5 py-0.5 text-xs text-[var(--muted)]">
                        ID only
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-[var(--muted)]">
                    Submitted {formatMoment(app.created_at)}
                  </p>
                </Link>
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
      </main>
    </div>
  );
}

export default function AdminVerificationQueuePage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminVerificationQueueBody />
    </RequireAuth>
  );
}
