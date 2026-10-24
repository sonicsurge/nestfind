"use client";

import { useEffect, useState } from "react";

import type { ListingPhoto } from "@/lib/listings";

type Props = {
  photos: ListingPhoto[];
  title: string;
};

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
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = prev;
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
          className={[
            "grid gap-2",
            side.length > 0
              ? "grid-cols-1 sm:grid-cols-2 sm:grid-rows-2 sm:aspect-[2/1]"
              : "grid-cols-1",
          ].join(" ")}
        >
          <div
            className={[
              "relative min-h-[14rem] overflow-hidden bg-[color-mix(in_srgb,var(--accent)_10%,white)]",
              side.length > 0 ? "sm:row-span-2 sm:min-h-0" : "aspect-[16/9]",
            ].join(" ")}
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={hero.url}
              alt={title}
              className="h-full w-full object-cover"
            />
          </div>
          {side.map((photo, index) => (
            <div
              key={photo.id}
              className={[
                "relative hidden overflow-hidden bg-[color-mix(in_srgb,var(--accent)_10%,white)] sm:block",
                side.length === 1 ? "sm:row-span-2" : "",
                side.length === 3 && index === 2 ? "sm:col-start-2" : "",
              ].join(" ")}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={photo.url}
                alt=""
                className="h-full w-full object-cover"
              />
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
