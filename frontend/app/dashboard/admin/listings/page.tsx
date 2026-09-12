"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import {
  approveListing,
  listPendingListings,
  rejectListing,
  type Listing,
} from "@/lib/listings";
import { RequireAuth } from "@/lib/require-auth";
import { DashboardChrome, PromiseBanner } from "../../_components/ScoutUi";
import { AdminNav } from "../_components/AdminNav";

function AdminListingsBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [pending, setPending] = useState<Listing[]>([]);
  const [rejectReasons, setRejectReasons] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setPending(await listPendingListings());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load queue.");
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

  async function onApprove(id: string) {
    setError(null);
    setMessage(null);
    try {
      await approveListing(id);
      setMessage("Listing approved and published.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed.");
    }
  }

  async function onReject(id: string) {
    const reason = (rejectReasons[id] ?? "").trim();
    if (reason.length < 3) {
      setError("Rejection reason must be at least 3 characters.");
      return;
    }
    setError(null);
    setMessage(null);
    try {
      await rejectListing(id, reason);
      setMessage("Listing rejected.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed.");
    }
  }

  return (
    <DashboardChrome title="Admin — listing moderation" onLogout={() => void onLogout()}>
      <AdminNav />
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Approve or reject listings waiting for review.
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
        Pending queue
      </h2>
      {pending.length === 0 ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          No listings pending review.
        </p>
      ) : (
        <ul className="mt-4 space-y-4 font-[family-name:var(--font-sans)] text-sm">
          {pending.map((listing) => (
            <li
              key={listing.id}
              className="rounded border border-[var(--muted)]/25 px-4 py-3"
            >
              <p>
                <strong>{listing.title}</strong>
              </p>
              <p className="mt-1 text-[var(--muted)]">
                KSh {listing.rent_ksh.toLocaleString()} · {listing.location_text} ·{" "}
                {listing.property_type?.name ?? "Type n/a"}
              </p>
              <p className="mt-1 text-[var(--muted)]">
                {listing.photos.length} photo
                {listing.photos.length === 1 ? "" : "s"}
              </p>
              <div className="mt-3 flex flex-wrap items-end gap-2">
                <button
                  type="button"
                  onClick={() => void onApprove(listing.id)}
                  className="rounded bg-[var(--accent)] px-3 py-1 text-white"
                >
                  Approve
                </button>
                <label className="flex min-w-[12rem] flex-1 flex-col gap-1">
                  <span className="text-xs text-[var(--muted)]">Reject reason</span>
                  <input
                    className="rounded border border-[var(--muted)]/30 bg-transparent px-2 py-1"
                    value={rejectReasons[listing.id] ?? ""}
                    onChange={(e) =>
                      setRejectReasons((prev) => ({
                        ...prev,
                        [listing.id]: e.target.value,
                      }))
                    }
                    placeholder="Why reject?"
                  />
                </label>
                <button
                  type="button"
                  onClick={() => void onReject(listing.id)}
                  className="rounded border border-red-700 px-3 py-1 text-red-700"
                >
                  Reject
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      <p className="mt-10 font-[family-name:var(--font-sans)] text-sm">
        <Link href="/" className="text-[var(--accent)] underline">
          Home
        </Link>
      </p>
    </DashboardChrome>
  );
}

export default function AdminListingsPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminListingsBody />
    </RequireAuth>
  );
}
