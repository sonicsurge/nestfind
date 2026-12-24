"use client";

import { useMemo, useState, type ReactNode } from "react";

import { EditableText } from "@/app/(public)/_components/EditableText";
import { ListingPhotoGallery } from "@/app/(public)/listings/[id]/ListingPhotoGallery";
import { COPY } from "@/lib/content-defaults";
import { useUtilityOptions } from "@/lib/content-hooks";
import type { Listing, ListingContact } from "@/lib/listings";
import { formatMoment } from "@/lib/dates";

const DESCRIPTION_PREVIEW = 320;

const SCOUT_REQUEST_HINT =
  "A Nestfind scout can view or inquire about this home after you submit a brief. No scout is assigned until admin review.";

function badgeLabel(badge: string): string {
  if (badge === "verified_poster") return "Verified poster";
  if (badge === "student_verified") return "Student verified";
  return "";
}

function bedsLabel({ bedrooms, property_type }: Listing): string {
  return bedrooms > 0
    ? `${bedrooms} bedroom${bedrooms === 1 ? "" : "s"}`
    : property_type.name;
}

function utilityPills(
  utilities: Record<string, boolean> | undefined,
  labels: Record<string, string>,
): string[] {
  if (!utilities) return [];
  const pills: string[] = [];
  for (const [key, label] of Object.entries(labels)) {
    if (utilities[key] === true) pills.push(label);
  }
  return pills;
}

function StaticMap({ lat, lng }: { lat: string; lng: string }) {
  const src = `https://www.openstreetmap.org/export/embed.html?bbox=${Number(lng) - 0.01}%2C${Number(lat) - 0.01}%2C${Number(lng) + 0.01}%2C${Number(lat) + 0.01}&layer=mapnik&marker=${lat}%2C${lng}`;
  return (
    <iframe
      title="Listing location map"
      src={src}
      className="mt-3 h-56 w-full rounded-xl border-0"
      loading="lazy"
      referrerPolicy="no-referrer"
    />
  );
}

type CostPanelProps = {
  listing: Listing;
  variant: "public" | "poster-preview";
  reportMsg?: string;
  onRequestScout?: () => void;
  onReportClick?: () => void;
};

function CostPanel({
  listing,
  variant,
  reportMsg = "",
  onRequestScout,
  onReportClick,
}: CostPanelProps) {
  const isPublic = variant === "public";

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

      {isPublic ? (
        <>
          <div className="mt-5 border-t border-[color-mix(in_srgb,var(--accent)_16%,transparent)] pt-4">
            <h2 className="font-[family-name:var(--font-display)] text-lg text-[var(--foreground)]">
              Scout
            </h2>
            <p className="mt-1 text-sm text-[var(--muted)]">
              {SCOUT_REQUEST_HINT}
            </p>
            <button
              type="button"
              onClick={onRequestScout}
              className="mt-3 w-full rounded bg-[var(--accent)] px-4 py-2.5 text-white"
            >
              Request a scout
            </button>
          </div>

          <p className="mt-5 text-sm leading-relaxed text-[var(--muted)]">
            <EditableText
              copyKey="shared.self_serve_promise"
              fallback={COPY.selfServePromise}
            />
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
        </>
      ) : null}
    </div>
  );
}

type ListingPublicViewProps = {
  listing: Listing;
  variant: "public" | "poster-preview";
  backLink?: ReactNode;
  reportMsg?: string;
  onRequestScout?: () => void;
  onReportClick?: () => void;
  contact?: ListingContact | null;
};

export function ListingPublicView({
  listing,
  variant,
  backLink,
  reportMsg = "",
  onRequestScout,
  onReportClick,
  contact,
}: ListingPublicViewProps) {
  const [descExpanded, setDescExpanded] = useState(false);
  const isPublic = variant === "public";
  const utilityOptions = useUtilityOptions();
  const utilityLabels = useMemo(
    () => Object.fromEntries(utilityOptions.map((item) => [item.key, item.label])),
    [utilityOptions],
  );

  const pills = useMemo(
    () => utilityPills(listing.utilities, utilityLabels),
    [listing.utilities, utilityLabels],
  );

  const badge = badgeLabel(listing.verification_badge);
  const hasPin = listing.lat != null && listing.lng != null;
  const description = listing.description?.trim() ?? "";
  const needsTruncate = description.length > DESCRIPTION_PREVIEW;
  const shownDescription =
    !needsTruncate || descExpanded
      ? description
      : `${description.slice(0, DESCRIPTION_PREVIEW).trimEnd()}…`;

  return (
    <div
      className={
        isPublic
          ? "mx-auto max-w-6xl px-4 pb-28 pt-8 sm:px-6 lg:pb-12 lg:pt-10"
          : "w-full"
      }
    >
      {backLink}

      <div className={backLink ? "mt-4" : undefined}>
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
        {bedsLabel(listing)}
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
                  Approximate location — exact pin only for the poster, staff,
                  assigned scout, or a seeker with an active viewing grant
                </p>
              ) : listing.pin_precision === "exact" ? (
                <p className="mt-2 text-sm text-[var(--muted)]">
                  Exact location (Nestfind only — not sent to external maps)
                </p>
              ) : null}
              {listing.pin_precision === "approximate" ? (
                <StaticMap
                  lat={String(listing.lat)}
                  lng={String(listing.lng)}
                />
              ) : (
                <p className="mt-3 rounded-xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] p-4 text-sm text-[var(--muted)]">
                  Exact location is available for your viewing, but Nestfind
                  does not send exact pins to an external map provider.
                </p>
              )}
            </section>
          ) : null}

          {contact && isPublic ? (
            <section className="rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-[color-mix(in_srgb,var(--background)_88%,white)] p-5">
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                Viewing contact
              </h2>
              <p className="mt-2 text-sm text-[var(--muted)]">
                Shown because your accompanied viewing is scheduled.
                {contact.access_expires_at
                  ? ` Access ends ${formatMoment(contact.access_expires_at)}.`
                  : ""}
              </p>
              <dl className="mt-4 space-y-2 text-sm text-[var(--foreground)]">
                <div>
                  <dt className="text-[var(--muted)]">Poster phone</dt>
                  <dd>{contact.phone}</dd>
                </div>
                <div>
                  <dt className="text-[var(--muted)]">Poster email</dt>
                  <dd>{contact.email}</dd>
                </div>
                {contact.caretaker_name || contact.caretaker_phone ? (
                  <div>
                    <dt className="text-[var(--muted)]">Caretaker</dt>
                    <dd>
                      {[contact.caretaker_name, contact.caretaker_phone]
                        .filter(Boolean)
                        .join(" · ")}
                    </dd>
                  </div>
                ) : null}
              </dl>
            </section>
          ) : null}

          {badge && isPublic ? (
            <section className="border-t border-[color-mix(in_srgb,var(--accent)_14%,transparent)] pt-8">
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                {badge}
              </h2>
              <p className="mt-2 text-sm leading-relaxed text-[var(--muted)]">
                Every listing on Nestfind comes from a verified poster. If
                anyone asks for money before a viewing, report it.
              </p>
            </section>
          ) : null}

          <section className="lg:hidden">
            <CostPanel
              listing={listing}
              variant={variant}
              reportMsg={reportMsg}
              onRequestScout={onRequestScout}
              onReportClick={onReportClick}
            />
          </section>
        </div>

        <aside className="sticky top-6 hidden lg:block">
          <CostPanel
            listing={listing}
            variant={variant}
            reportMsg={reportMsg}
            onRequestScout={onRequestScout}
            onReportClick={onReportClick}
          />
        </aside>
      </div>

      {isPublic ? (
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
              onClick={onRequestScout}
              className="shrink-0 rounded bg-[var(--accent)] px-4 py-2.5 text-sm text-white"
            >
              Request a scout
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
