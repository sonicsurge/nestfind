"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ListingCard } from "@/app/(public)/_components/ListingCard";
import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, type AuthUser } from "@/lib/auth";
import {
  listPendingListings,
  listPendingPropertyTypes,
  moderatePropertyType,
  statusLabel,
  type Listing,
  type PropertyType,
} from "@/lib/listings";
import { RequireAuth } from "@/lib/require-auth";
import { AdminNav } from "../_components/AdminNav";

function AdminListingsBody() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [pending, setPending] = useState<Listing[]>([]);
  const [pendingTypes, setPendingTypes] = useState<PropertyType[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function decideType(id: string, action: "approve" | "reject") {
    setError(null);
    try {
      await moderatePropertyType(id, action);
      setPendingTypes(await listPendingPropertyTypes());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update type.");
    }
  }

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const [listings, types] = await Promise.all([
        listPendingListings(),
        listPendingPropertyTypes(),
      ]);
      setPending(listings);
      setPendingTypes(types);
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
          Admin — listing moderation
        </h1>
        <AdminNav />
        <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Open a listing to preview how it will look, then approve or reject.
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
          Pending property types
        </h2>
        <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Custom type names are public text. Approve a name before the listing
          that uses it can be approved.
        </p>
        {pendingTypes.length === 0 ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No property types pending review.
          </p>
        ) : (
          <ul className="mt-4 grid gap-2">
            {pendingTypes.map((t) => (
              <li
                key={t.id}
                className="flex items-center justify-between gap-3 rounded border border-[var(--muted)]/40 px-3 py-2 font-[family-name:var(--font-sans)] text-sm"
              >
                <span>{t.name}</span>
                <span className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => void decideType(t.id, "approve")}
                    className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)]"
                  >
                    Approve
                  </button>
                  <button
                    type="button"
                    onClick={() => void decideType(t.id, "reject")}
                    className="rounded border border-[var(--muted)]/60 px-3 py-1"
                  >
                    Reject
                  </button>
                </span>
              </li>
            ))}
          </ul>
        )}

        <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
          Pending queue
        </h2>
        {pending.length === 0 ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No listings pending review.
          </p>
        ) : (
          <ul className="mt-8 grid grid-cols-1 gap-4">
            {pending.map((listing) => (
              <li key={listing.id} className="relative">
                {(listing.open_report_count ?? 0) > 0 && (
                  <span className="absolute right-3 top-3 z-10 rounded bg-red-600 px-2 py-0.5 font-[family-name:var(--font-sans)] text-xs font-semibold text-white">
                    Open report
                  </span>
                )}
                <ListingCard
                  listing={listing}
                  href={`/dashboard/admin/listings/${listing.id}`}
                  statusText={statusLabel(listing.status)}
                />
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

export default function AdminListingsPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminListingsBody />
    </RequireAuth>
  );
}
