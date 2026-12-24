"use client";

import { useEffect, useState } from "react";

import { lockBodyScroll, unlockBodyScroll } from "@/lib/body-scroll-lock";
import type { ListingPhoto } from "@/lib/listings";

type Props = {
  photos: ListingPhoto[];
  title: string;
};

const PHOTO_TILE =
  "relative overflow-hidden bg-[color-mix(in_srgb,var(--accent)_10%,white)]";
// Taken out of the layout, so a tall photo cannot stretch its row.
const PHOTO_FILL = "absolute inset-0 h-full w-full object-cover";

/** The side photos always fill the 2x2 area to the right of the main photo. */
function sideTileSpan(count: number, index: number): string {
  if (count === 1) return "sm:col-span-2 sm:row-span-2";
  if (count === 2) return "sm:col-span-2";
  if (count === 3 && index === 2) return "sm:col-span-2";
  return "";
}

export function ListingPhotoGallery({ photos, title }: Props) {
  const [showAll, setShowAll] = useState(false);
  const sorted = [...photos].sort((a, b) => a.sort_order - b.sort_order);
  const hero = sorted[0];
  const side = sorted.slice(1, 5);

  useEffect(() => {
    if (!showAll) return;
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setShowAll(false);
    }
    document.addEventListener("keydown", onKey);
    lockBodyScroll();
    return () => {
      document.removeEventListener("keydown", onKey);
      unlockBodyScroll();
    };
  }, [showAll]);

  if (!hero) {
    return (
      <div className="flex aspect-[16/9] w-full items-center justify-center rounded-2xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--accent)_8%,white)] font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        No photos yet
      </div>
    );
  }

  return (
    <>
      <div className="relative overflow-hidden rounded-2xl">
        <div
          className={
            side.length > 0
              ? "grid gap-2 sm:aspect-[2/1] sm:grid-cols-4 sm:grid-rows-2"
              : "grid"
          }
        >
          <div
            className={[
              PHOTO_TILE,
              side.length > 0
                ? "aspect-[3/2] sm:col-span-2 sm:row-span-2 sm:aspect-auto"
                : "aspect-[3/2] sm:aspect-[16/9]",
            ].join(" ")}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={hero.url} alt={title} className={PHOTO_FILL} />
          </div>
          {side.map((photo, index) => (
            <div
              key={photo.id}
              className={`${PHOTO_TILE} hidden sm:block ${sideTileSpan(side.length, index)}`}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={photo.url} alt="" className={PHOTO_FILL} />
            </div>
          ))}
        </div>
        {sorted.length > 1 ? (
          <button
            type="button"
            onClick={() => setShowAll(true)}
            className="absolute bottom-3 right-3 rounded-lg border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-[color-mix(in_srgb,var(--background)_92%,white)] px-3 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)] shadow-sm transition duration-150 hover:border-[var(--accent)] motion-reduce:transition-none"
          >
            Show all photos
          </button>
        ) : null}
      </div>

      {showAll ? (
        <div
          className="fixed inset-0 z-50 flex items-end justify-center bg-black/50 p-4 sm:items-center"
          role="dialog"
          aria-modal="true"
          aria-label="All photos"
          onClick={() => setShowAll(false)}
        >
          <div
            className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-[var(--background)] p-4 shadow-lg sm:p-6"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
                All photos
              </h2>
              <button
                type="button"
                onClick={() => setShowAll(false)}
                className="font-[family-name:var(--font-sans)] text-sm text-[var(--muted)] hover:text-[var(--accent)]"
              >
                Close
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              {sorted.map((photo) => (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  key={photo.id}
                  src={photo.url}
                  alt=""
                  className="w-full rounded-xl object-cover"
                />
              ))}
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
