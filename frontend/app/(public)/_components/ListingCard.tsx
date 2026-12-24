"use client";

import Link from "next/link";
import { useMemo } from "react";

import { useUtilityOptions } from "@/lib/content-hooks";
import type { Listing } from "@/lib/listings";

function badgeLabel(badge: string): string {
  if (badge === "verified_poster") return "Verified poster";
  if (badge === "student_verified") return "Student verified";
  return "";
}

function bedsLabel(listing: Listing): string {
  return listing.bedrooms > 0 ? `${listing.bedrooms} bed` : listing.property_type.name;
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

type Props = {
  listing: Listing;
  /** Public browse origin; required when `href` is omitted. */
  browseFrom?: "student" | "general";
  /** Override link target (e.g. poster manage). Defaults to public listing. */
  href?: string;
  /** Poster workflow status; replaces the approximate-pin footer when set. */
  statusText?: string;
  highlighted?: boolean;
  onHoverChange?: (listingId: string | null) => void;
  distanceKm?: number | null;
};

export function ListingCard({
  listing,
  browseFrom,
  href,
  statusText,
  highlighted,
  onHoverChange,
  distanceKm,
}: Props) {
  const photo = listing.photos[0]?.url;
  const badge = badgeLabel(listing.verification_badge);
  const showMoveIn =
    listing.move_in_total != null && listing.move_in_total !== listing.rent_ksh;
  const utilityOptions = useUtilityOptions();
  const utilityLabels = useMemo(
    () => Object.fromEntries(utilityOptions.map((item) => [item.key, item.label])),
    [utilityOptions],
  );
  const pills = utilityPills(listing.utilities, utilityLabels);
  const linkHref =
    href ??
    (browseFrom
      ? `/listings/${listing.id}?from=${browseFrom}`
      : `/listings/${listing.id}`);

  return (
    <li data-listing-id={listing.id} className="min-w-0">
      <Link
        href={linkHref}
        onMouseEnter={() => onHoverChange?.(listing.id)}
        onMouseLeave={() => onHoverChange?.(null)}
        onFocus={() => onHoverChange?.(listing.id)}
        onBlur={() => onHoverChange?.(null)}
        className={[
          "group flex flex-col overflow-hidden rounded-2xl border bg-[color-mix(in_srgb,var(--background)_55%,white)] transition duration-150 sm:flex-row",
          highlighted
            ? "border-[var(--accent)] shadow-[0_0_0_1px_var(--accent)]"
            : "border-[color-mix(in_srgb,var(--accent)_16%,transparent)] hover:border-[color-mix(in_srgb,var(--accent)_40%,transparent)] hover:shadow-sm",
        ].join(" ")}
      >
        <div className="relative aspect-[16/11] w-full shrink-0 overflow-hidden bg-[color-mix(in_srgb,var(--accent)_12%,white)] sm:aspect-auto sm:h-auto sm:w-[38%] sm:min-h-[9.5rem]">
          {photo ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={photo}
              alt=""
              className="absolute inset-0 h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
            />
          ) : (
            <div className="flex h-full min-h-[9.5rem] items-center justify-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              No photo
            </div>
          )}
          {badge ? (
            <span className="absolute left-3 top-3 rounded-full bg-[var(--accent)] px-2.5 py-1 font-[family-name:var(--font-sans)] text-xs font-medium text-white">
              {badge}
            </span>
          ) : null}
          <span className="absolute bottom-3 left-3 rounded-full bg-white/95 px-2.5 py-1 font-[family-name:var(--font-sans)] text-xs text-[var(--foreground)] shadow-sm">
            {listing.property_type.name}
          </span>
        </div>

        <div className="flex min-w-0 flex-1 flex-col gap-1.5 p-4 font-[family-name:var(--font-sans)]">
          <div className="flex items-start justify-between gap-3">
            <p className="min-w-0 flex-1 text-base font-semibold leading-snug text-[var(--foreground)] group-hover:text-[var(--accent)]">
              {listing.title}
            </p>
            <p className="shrink-0 text-base font-semibold text-[var(--accent)]">
              KSh {listing.rent_ksh.toLocaleString()}
              <span className="text-sm font-normal text-[var(--muted)]">
                {" "}
                / mo
              </span>
            </p>
          </div>

          <p className="text-sm text-[var(--muted)]">{listing.location_text}</p>

          {distanceKm != null && Number.isFinite(distanceKm) ? (
            <p className="text-sm text-[var(--accent)]">
              {distanceKm < 10
                ? `${distanceKm.toFixed(1)} km from campus`
                : `${Math.round(distanceKm)} km from campus`}
            </p>
          ) : null}

          <p className="text-sm text-[var(--muted)]">
            {bedsLabel(listing)}
            {listing.is_furnished ? " · Furnished" : ""}
            {showMoveIn
              ? ` · Move-in KSh ${listing.move_in_total.toLocaleString()}`
              : ""}
          </p>

          {pills.length > 0 ? (
            <div className="mt-1 flex flex-wrap gap-1.5">
              {pills.map((label) => (
                <span
                  key={label}
                  className="rounded-full bg-[color-mix(in_srgb,var(--accent)_12%,transparent)] px-2.5 py-0.5 text-xs text-[var(--accent)]"
                >
                  {label}
                </span>
              ))}
            </div>
          ) : null}

          {statusText ? (
            <p className="mt-auto pt-1 text-xs font-medium text-[var(--foreground)]">
              {statusText}
            </p>
          ) : listing.pin_precision === "approximate" ? (
            <p className="mt-auto pt-1 text-xs text-[var(--muted)]">
              Approximate location
            </p>
          ) : null}
        </div>
      </Link>
    </li>
  );
}
