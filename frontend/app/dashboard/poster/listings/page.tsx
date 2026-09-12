"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { RequireAuth } from "@/lib/require-auth";
import {
  fetchMyListings,
  statusLabel,
  type Listing,
} from "@/lib/listings";

function ListingsBody() {
  const [listings, setListings] = useState<Listing[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setError(null);
    setLoading(true);
    try {
      setListings(await fetchMyListings());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load listings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-lg flex-col px-6 py-12">
      <div className="flex items-center justify-between gap-4">
        <Link
          href="/"
          className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]"
        >
          Nestfind
        </Link>
        <Link
          href="/dashboard/poster"
          className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
        >
          Dashboard
        </Link>
      </div>
      <div className="mt-10 flex items-end justify-between gap-4">
        <h1 className="font-[family-name:var(--font-display)] text-3xl">
          My listings
        </h1>
        <Link
          href="/dashboard/poster/listings/new"
          className="rounded bg-[var(--accent)] px-3 py-2 font-[family-name:var(--font-sans)] text-sm text-white"
        >
          New listing
        </Link>
      </div>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Draft, submit for review, and track approval status.
      </p>
      {loading ? (
        <p className="mt-8 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Loading…
        </p>
      ) : null}
      {error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <ul className="mt-8 flex flex-col gap-4 font-[family-name:var(--font-sans)]">
        {listings.map((listing) => (
          <li key={listing.id} className="border-b border-[var(--muted)]/30 pb-4">
            <Link
              href={`/dashboard/poster/listings/${listing.id}`}
              className="text-lg text-[var(--foreground)] underline-offset-2 hover:underline"
            >
              {listing.title}
            </Link>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {statusLabel(listing.status)} · KSh {listing.rent_ksh.toLocaleString()} ·{" "}
              {listing.location_text}
            </p>
          </li>
        ))}
        {!loading && listings.length === 0 ? (
          <li className="text-sm text-[var(--muted)]">No listings yet.</li>
        ) : null}
      </ul>
    </main>
  );
}

export default function PosterListingsPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <ListingsBody />
    </RequireAuth>
  );
}
