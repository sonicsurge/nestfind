"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ListingCard } from "@/app/(public)/_components/ListingCard";
import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, type AuthUser } from "@/lib/auth";
import {
  listPendingListings,
  statusLabel,
  type Listing,
} from "@/lib/listings";
import { RequireAuth } from "@/lib/require-auth";
import { AdminNav } from "../_components/AdminNav";

function AdminListingsBody() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [pending, setPending] = useState<Listing[]>([]);
  const [error, setError] = useState<string | null>(null);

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
          Pending queue
        </h2>
        {pending.length === 0 ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No listings pending review.
          </p>
        ) : (
          <ul className="mt-8 grid grid-cols-1 gap-4">
            {pending.map((listing) => (
              <ListingCard
                key={listing.id}
                listing={listing}
                href={`/dashboard/admin/listings/${listing.id}`}
                statusText={statusLabel(listing.status)}
              />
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
