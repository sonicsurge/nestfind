"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { ListingCard } from "@/app/(public)/_components/ListingCard";
import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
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
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-12 pt-8 sm:px-6">
        <Link
          href="/dashboard/poster"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          Poster dashboard
        </Link>
        <div className="mt-8 flex flex-wrap items-end justify-between gap-4">
          <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">
            My listings
          </h1>
          <Link
            href="/dashboard/poster/listings/new"
            className="rounded bg-[var(--accent)] px-3 py-2 font-[family-name:var(--font-sans)] text-sm text-white"
          >
            New listing
          </Link>
        </div>
        <p className="mt-3 max-w-xl font-[family-name:var(--font-sans)] text-[var(--muted)]">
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
        {!loading && listings.length === 0 ? (
          <p className="mt-8 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No listings yet.
          </p>
        ) : (
          <ul className="mt-8 grid grid-cols-1 gap-4">
            {listings.map((listing) => (
              <ListingCard
                key={listing.id}
                listing={listing}
                href={`/dashboard/poster/listings/${listing.id}`}
                statusText={
                  listing.moderation_hold
                    ? "Under moderation review"
                    : statusLabel(listing.status)
                }
              />
            ))}
          </ul>
        )}
      </main>
    </div>
  );
}

export default function PosterListingsPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <ListingsBody />
    </RequireAuth>
  );
}
