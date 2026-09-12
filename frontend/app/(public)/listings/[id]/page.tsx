"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import {
  fetchListingContact,
  fetchPublicListing,
  reportListing,
  SELF_SERVE_PROMISE,
  type ListingContact,
  type ReportReason,
} from "@/lib/browse";
import { getAccessToken } from "@/lib/auth";
import type { Listing } from "@/lib/listings";

function badgeLabel(badge: string): string {
  if (badge === "verified_poster") return "Verified poster";
  if (badge === "student_verified") return "Student verified";
  return "";
}

function StaticMap({ lat, lng }: { lat: string; lng: string }) {
  const src = `https://www.openstreetmap.org/export/embed.html?bbox=${Number(lng) - 0.01}%2C${Number(lat) - 0.01}%2C${Number(lng) + 0.01}%2C${Number(lat) + 0.01}&layer=mapnik&marker=${lat}%2C${lng}`;
  return (
    <iframe
      title="Listing location map"
      src={src}
      className="mt-4 h-56 w-full border-0"
      loading="lazy"
      referrerPolicy="no-referrer-when-downgrade"
    />
  );
}

export default function ListingDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const [listing, setListing] = useState<Listing | null>(null);
  const [error, setError] = useState("");
  const [contact, setContact] = useState<ListingContact | null>(null);
  const [contactError, setContactError] = useState("");
  const [contactLoading, setContactLoading] = useState(false);
  const [showReport, setShowReport] = useState(false);
  const [reportReason, setReportReason] =
    useState<ReportReason>("pay_before_viewing");
  const [reportDetails, setReportDetails] = useState("");
  const [reportMsg, setReportMsg] = useState("");
  const [reportError, setReportError] = useState("");
  const [reportBusy, setReportBusy] = useState(false);
  const [loggedIn, setLoggedIn] = useState(false);

  useEffect(() => {
    setLoggedIn(!!getAccessToken());
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await fetchPublicListing(params.id);
        if (!cancelled) setListing(data);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not load listing.");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [params.id]);

  async function revealContact() {
    if (!getAccessToken()) {
      router.push(`/login?next=/listings/${params.id}`);
      return;
    }
    setContactLoading(true);
    setContactError("");
    try {
      const data = await fetchListingContact(params.id);
      setContact(data);
    } catch (err) {
      setContactError(err instanceof Error ? err.message : "Could not load contact.");
    } finally {
      setContactLoading(false);
    }
  }

  async function onReport(event: FormEvent) {
    event.preventDefault();
    if (!getAccessToken()) {
      router.push(`/login?next=/listings/${params.id}`);
      return;
    }
    setReportBusy(true);
    setReportError("");
    setReportMsg("");
    try {
      await reportListing(params.id, {
        reason: reportReason,
        details: reportDetails,
      });
      setReportMsg("Thanks — we received your report.");
      setShowReport(false);
      setReportDetails("");
    } catch (err) {
      setReportError(err instanceof Error ? err.message : "Report failed.");
    } finally {
      setReportBusy(false);
    }
  }

  if (error) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)]">
        <p className="text-red-700">{error}</p>
        <Link href="/browse/general" className="mt-4 inline-block text-[var(--accent)]">
          Back to browse
        </Link>
      </main>
    );
  }

  if (!listing) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Loading listing…
      </main>
    );
  }

  const badge = badgeLabel(listing.verification_badge);
  const hasPin = listing.lat != null && listing.lng != null;

  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <Link
        href="/browse/general"
        className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
      >
        ← Back to browse
      </Link>

      <h1 className="mt-4 font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] sm:text-4xl">
        {listing.title}
      </h1>
      <p className="mt-2 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        {listing.location_text} · {listing.property_type.name}
      </p>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-xl text-[var(--foreground)]">
        KSh {listing.rent_ksh.toLocaleString()} / month
      </p>
      <div className="mt-3 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        <p>
          Rent: KSh {listing.rent_ksh.toLocaleString()}
          {listing.deposit_ksh != null
            ? ` · Deposit: KSh ${listing.deposit_ksh.toLocaleString()}`
            : ""}
          {listing.advance_ksh != null
            ? ` · Advance: KSh ${listing.advance_ksh.toLocaleString()}`
            : ""}
        </p>
        <p className="mt-1 text-base text-[var(--foreground)]">
          Total move-in: KSh {listing.move_in_total.toLocaleString()}
        </p>
      </div>
      {badge ? (
        <p className="mt-2 font-[family-name:var(--font-sans)] text-xs uppercase tracking-wide text-[var(--accent)]">
          {badge}
        </p>
      ) : null}

      {listing.photos.length > 0 ? (
        <div className="mt-8 flex gap-3 overflow-x-auto pb-2">
          {listing.photos.map((photo) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              key={photo.id}
              src={photo.url}
              alt=""
              className="h-52 w-72 shrink-0 object-cover"
            />
          ))}
        </div>
      ) : null}

      <section className="mt-8 font-[family-name:var(--font-sans)]">
        <h2 className="font-[family-name:var(--font-display)] text-xl">Details</h2>
        <ul className="mt-3 space-y-1 text-sm text-[var(--muted)]">
          <li>
            Bedrooms: {listing.bedrooms === 0 ? "Bedsitter" : listing.bedrooms}
          </li>
          <li>Furnished: {listing.is_furnished ? "Yes" : "No"}</li>
          <li>
            Utilities:{" "}
            {Object.entries(listing.utilities || {})
              .filter(([, on]) => on)
              .map(([key]) => key)
              .join(", ") || "—"}
          </li>
        </ul>
        {listing.description ? (
          <p className="mt-4 whitespace-pre-wrap text-[var(--foreground)]">
            {listing.description}
          </p>
        ) : null}
      </section>

      {hasPin ? (
        <section className="mt-8">
          <h2 className="font-[family-name:var(--font-display)] text-xl">Location</h2>
          {listing.pin_precision === "approximate" ? (
            <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              Approximate location — exact pin after viewing is scheduled
            </p>
          ) : listing.pin_precision === "exact" ? (
            <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              Exact location
            </p>
          ) : null}
          <StaticMap lat={String(listing.lat)} lng={String(listing.lng)} />
        </section>
      ) : null}

      <section className="mt-10 font-[family-name:var(--font-sans)]">
        <h2 className="font-[family-name:var(--font-display)] text-xl">Contact</h2>
        <p className="mt-2 text-sm text-[var(--muted)]">
          {loggedIn
            ? "Contact unlocks after a viewing is scheduled (poster and staff always can view)."
            : "Log in after a viewing is scheduled to see poster and caretaker contact."}
        </p>
        {contact ? (
          <div className="mt-3 space-y-1 text-[var(--foreground)]">
            <p>Phone: {contact.phone || "—"}</p>
            <p>Email: {contact.email}</p>
            {contact.caretaker_name || contact.caretaker_phone ? (
              <div className="mt-3 border-t border-[color-mix(in_srgb,var(--accent)_20%,transparent)] pt-3">
                <p className="text-sm text-[var(--muted)]">Caretaker</p>
                <p>{contact.caretaker_name || "—"}</p>
                <p>Phone: {contact.caretaker_phone || "—"}</p>
              </div>
            ) : null}
          </div>
        ) : (
          <button
            type="button"
            onClick={revealContact}
            disabled={contactLoading}
            className="mt-3 rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
          >
            {contactLoading
              ? "Loading…"
              : loggedIn
                ? "Show contact"
                : "Log in to contact"}
          </button>
        )}
        {contactError ? (
          <p className="mt-2 text-sm text-red-700">{contactError}</p>
        ) : null}
      </section>

      <section className="mt-10 font-[family-name:var(--font-sans)]">
        <p className="text-sm leading-relaxed text-[var(--muted)]">
          {SELF_SERVE_PROMISE}
        </p>
        {reportMsg ? (
          <p className="mt-3 text-sm text-[var(--accent)]">{reportMsg}</p>
        ) : null}
        <button
          type="button"
          onClick={() => {
            if (!getAccessToken()) {
              router.push(`/login?next=/listings/${params.id}`);
              return;
            }
            setShowReport(true);
          }}
          className="mt-4 rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)]"
        >
          Report listing
        </button>
      </section>

      {showReport ? (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center">
          <form
            onSubmit={onReport}
            className="w-full max-w-md rounded bg-[var(--background)] p-6 shadow-lg"
          >
            <h3 className="font-[family-name:var(--font-display)] text-xl">
              Report this listing
            </h3>
            <label className="mt-4 flex flex-col gap-1 text-sm">
              <span className="text-[var(--muted)]">Reason</span>
              <select
                value={reportReason}
                onChange={(e) => setReportReason(e.target.value as ReportReason)}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
              >
                <option value="pay_before_viewing">Pay before viewing</option>
                <option value="fake_listing">Fake listing</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="mt-3 flex flex-col gap-1 text-sm">
              <span className="text-[var(--muted)]">Details (optional)</span>
              <textarea
                value={reportDetails}
                onChange={(e) => setReportDetails(e.target.value)}
                rows={3}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
              />
            </label>
            {reportError ? (
              <p className="mt-2 text-sm text-red-700">{reportError}</p>
            ) : null}
            <div className="mt-5 flex justify-end gap-3 text-sm">
              <button
                type="button"
                onClick={() => setShowReport(false)}
                className="px-3 py-2 text-[var(--muted)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={reportBusy}
                className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
              >
                {reportBusy ? "Sending…" : "Submit report"}
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </main>
  );
}
