"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useMemo, useState } from "react";

import { ListingPhotoGallery } from "@/app/(public)/listings/[id]/ListingPhotoGallery";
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

const UTILITY_LABELS: Record<string, string> = {
  wifi: "Wi‑Fi",
  water: "Water",
  power: "Power",
  garbage: "Garbage",
};

const DESCRIPTION_PREVIEW = 320;

function badgeLabel(badge: string): string {
  if (badge === "verified_poster") return "Verified poster";
  if (badge === "student_verified") return "Student verified";
  return "";
}

function bedsLabel(bedrooms: number): string {
  return bedrooms > 0 ? `${bedrooms} bedroom${bedrooms === 1 ? "" : "s"}` : "Bedsitter";
}

function utilityPills(utilities: Record<string, boolean> | undefined): string[] {
  if (!utilities) return [];
  const pills: string[] = [];
  for (const [key, label] of Object.entries(UTILITY_LABELS)) {
    if (utilities[key] === true) pills.push(label);
  }
  return pills;
}

function browseBackHref(from: string | null): string {
  if (from === "student") return "/browse/student";
  if (from === "general") return "/browse/general";
  return "/browse/general";
}

function StaticMap({ lat, lng }: { lat: string; lng: string }) {
  const src = `https://www.openstreetmap.org/export/embed.html?bbox=${Number(lng) - 0.01}%2C${Number(lat) - 0.01}%2C${Number(lng) + 0.01}%2C${Number(lat) + 0.01}&layer=mapnik&marker=${lat}%2C${lng}`;
  return (
    <iframe
      title="Listing location map"
      src={src}
      className="mt-3 h-56 w-full rounded-xl border-0"
      loading="lazy"
      referrerPolicy="no-referrer-when-downgrade"
    />
  );
}

type CostContactPanelProps = {
  listing: Listing;
  loggedIn: boolean;
  contact: ListingContact | null;
  contactLoading: boolean;
  contactError: string;
  reportMsg: string;
  onRevealContact: () => void;
  onReportClick: () => void;
};

function CostContactPanel({
  listing,
  loggedIn,
  contact,
  contactLoading,
  contactError,
  reportMsg,
  onRevealContact,
  onReportClick,
}: CostContactPanelProps) {
  return (
    <div className="rounded-2xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_88%,white)] p-5 font-[family-name:var(--font-sans)] shadow-sm">
      <p className="text-sm text-[var(--muted)]">
        <span className="text-2xl font-semibold text-[var(--foreground)]">
          KSh {listing.rent_ksh.toLocaleString()}
        </span>{" "}
        / month
      </p>
      <div className="mt-3 space-y-1 text-sm text-[var(--muted)]">
        {listing.deposit_ksh != null ? (
          <p>Deposit: KSh {listing.deposit_ksh.toLocaleString()}</p>
        ) : null}
        {listing.advance_ksh != null ? (
          <p>Advance: KSh {listing.advance_ksh.toLocaleString()}</p>
        ) : null}
      </div>
      <p className="mt-3 text-base font-semibold text-[var(--foreground)]">
        Total move-in: KSh {listing.move_in_total.toLocaleString()}
      </p>

      <div className="mt-5 border-t border-[color-mix(in_srgb,var(--accent)_16%,transparent)] pt-4">
        <h2 className="font-[family-name:var(--font-display)] text-lg text-[var(--foreground)]">
          Contact
        </h2>
        <p className="mt-1 text-sm text-[var(--muted)]">
          {loggedIn
            ? "Signed-in users can view poster and caretaker contact."
            : "Log in to see poster and caretaker contact."}
        </p>
        {contact ? (
          <div className="mt-3 space-y-1 text-[var(--foreground)]">
            <p>Phone: {contact.phone || "—"}</p>
            <p>Email: {contact.email}</p>
            {contact.caretaker_name || contact.caretaker_phone ? (
              <div className="mt-3 border-t border-[color-mix(in_srgb,var(--accent)_16%,transparent)] pt-3">
                <p className="text-sm text-[var(--muted)]">Caretaker</p>
                <p>{contact.caretaker_name || "—"}</p>
                <p>Phone: {contact.caretaker_phone || "—"}</p>
              </div>
            ) : null}
          </div>
        ) : (
          <button
            type="button"
            onClick={onRevealContact}
            disabled={contactLoading}
            className="mt-3 w-full rounded bg-[var(--accent)] px-4 py-2.5 text-white disabled:opacity-60"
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
      </div>

      <p className="mt-5 text-sm leading-relaxed text-[var(--muted)]">
        {SELF_SERVE_PROMISE}
      </p>
      {reportMsg ? (
        <p className="mt-3 text-sm text-[var(--accent)]">{reportMsg}</p>
      ) : null}
      <button
        type="button"
        onClick={onReportClick}
        className="mt-4 w-full rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)]"
      >
        Report listing
      </button>
    </div>
  );
}

function ListingDetailPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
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
  const [descExpanded, setDescExpanded] = useState(false);

  const backHref = browseBackHref(searchParams.get("from"));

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

  function openReport() {
    if (!getAccessToken()) {
      router.push(`/login?next=/listings/${params.id}`);
      return;
    }
    setShowReport(true);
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

  const pills = useMemo(
    () => (listing ? utilityPills(listing.utilities) : []),
    [listing],
  );

  if (error) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)]">
        <p className="text-red-700">{error}</p>
        <Link
          href={backHref}
          className="mt-4 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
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
  const description = listing.description?.trim() ?? "";
  const needsTruncate = description.length > DESCRIPTION_PREVIEW;
  const shownDescription =
    !needsTruncate || descExpanded
      ? description
      : `${description.slice(0, DESCRIPTION_PREVIEW).trimEnd()}…`;

  const contactCtaLabel = contactLoading
    ? "Loading…"
    : contact
      ? "Contact shown"
      : loggedIn
        ? "Show contact"
        : "Log in to contact";

  return (
    <main className="mx-auto max-w-6xl px-4 pb-28 pt-8 sm:px-6 lg:pb-12 lg:pt-10">
      <Link
        href={backHref}
        className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
      >
        ← Back to browse
      </Link>

      <div className="mt-4">
        <ListingPhotoGallery photos={listing.photos} title={listing.title} />
      </div>

      <div className="mt-6 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] sm:text-4xl">
            {listing.title}
          </h1>
          <p className="mt-2 font-[family-name:var(--font-sans)] text-[var(--muted)]">
            {listing.location_text} · {listing.property_type.name}
          </p>
        </div>
        {badge ? (
          <span className="shrink-0 rounded-full bg-[var(--accent)] px-3 py-1 font-[family-name:var(--font-sans)] text-xs font-medium uppercase tracking-wide text-white">
            {badge}
          </span>
        ) : null}
      </div>

      <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        {bedsLabel(listing.bedrooms)}
        {listing.is_furnished ? " · Furnished" : " · Unfurnished"}
        {pills.length > 0 ? ` · ${pills.join(" · ")}` : ""}
      </p>

      <div className="mt-8 grid gap-10 lg:grid-cols-[minmax(0,1.4fr)_minmax(17rem,22rem)] lg:items-start">
        <div className="min-w-0 space-y-10 font-[family-name:var(--font-sans)]">
          {description ? (
            <section>
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                About this place
              </h2>
              <p className="mt-3 whitespace-pre-wrap text-[var(--foreground)]">
                {shownDescription}
              </p>
              {needsTruncate ? (
                <button
                  type="button"
                  onClick={() => setDescExpanded((value) => !value)}
                  className="mt-2 text-sm font-medium text-[var(--accent)]"
                >
                  {descExpanded ? "Show less" : "Show more"}
                </button>
              ) : null}
            </section>
          ) : null}

          {pills.length > 0 ? (
            <section>
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                What this place offers
              </h2>
              <ul className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {pills.map((label) => (
                  <li
                    key={label}
                    className="rounded-lg border border-[color-mix(in_srgb,var(--accent)_14%,transparent)] bg-[color-mix(in_srgb,var(--background)_70%,white)] px-3 py-2 text-sm text-[var(--foreground)]"
                  >
                    {label}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {hasPin ? (
            <section>
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                Location
              </h2>
              {listing.pin_precision === "approximate" ? (
                <p className="mt-2 text-sm text-[var(--muted)]">
                  Approximate location — exact pin after viewing is scheduled
                </p>
              ) : listing.pin_precision === "exact" ? (
                <p className="mt-2 text-sm text-[var(--muted)]">Exact location</p>
              ) : null}
              <StaticMap lat={String(listing.lat)} lng={String(listing.lng)} />
            </section>
          ) : null}

          {badge ? (
            <section className="border-t border-[color-mix(in_srgb,var(--accent)_14%,transparent)] pt-8">
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                {badge}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-[var(--muted)]">
                Every listing on Nestfind comes from a verified poster. If anyone
                asks for money before a viewing, report it.
              </p>
            </section>
          ) : null}

          {/* Mobile inline costs when sticky aside is hidden */}
          <section className="lg:hidden">
            <CostContactPanel
              listing={listing}
              loggedIn={loggedIn}
              contact={contact}
              contactLoading={contactLoading}
              contactError={contactError}
              reportMsg={reportMsg}
              onRevealContact={revealContact}
              onReportClick={openReport}
            />
          </section>
        </div>

        <aside className="sticky top-6 hidden lg:block">
          <CostContactPanel
            listing={listing}
            loggedIn={loggedIn}
            contact={contact}
            contactLoading={contactLoading}
            contactError={contactError}
            reportMsg={reportMsg}
            onRevealContact={revealContact}
            onReportClick={openReport}
          />
        </aside>
      </div>

      {/* Mobile bottom sticky bar */}
      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_94%,white)]/95 px-4 py-3 backdrop-blur-sm lg:hidden">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 font-[family-name:var(--font-sans)]">
          <div className="min-w-0">
            <p className="text-sm font-semibold text-[var(--foreground)]">
              KSh {listing.rent_ksh.toLocaleString()}
              <span className="font-normal text-[var(--muted)]"> / mo</span>
            </p>
            <p className="truncate text-xs text-[var(--muted)]">
              Move-in KSh {listing.move_in_total.toLocaleString()}
            </p>
          </div>
          <button
            type="button"
            onClick={revealContact}
            disabled={contactLoading || !!contact}
            className="shrink-0 rounded bg-[var(--accent)] px-4 py-2.5 text-sm text-white disabled:opacity-70"
          >
            {contactCtaLabel}
          </button>
        </div>
      </div>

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

export default function ListingDetailPageRoute() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading listing…
        </main>
      }
    >
      <ListingDetailPage />
    </Suspense>
  );
}
