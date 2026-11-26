"use client";

import { useState } from "react";

import {
  createPropertyType,
  createUniversity,
  createUtility,
  refreshContent,
} from "@/lib/content";

export type CatalogAddKind = "property" | "university" | "utility";

type Props = {
  kind: CatalogAddKind | null;
  onClose: () => void;
  onSaved: () => void;
};

export function CatalogAddDialog({ kind, onClose, onSaved }: Props) {
  const [name, setName] = useState("");
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  if (!kind) return null;

  const title =
    kind === "property"
      ? "Add property type"
      : kind === "university"
        ? "Add university"
        : "Add utility";

  async function save() {
    setPending(true);
    setError("");
    try {
      if (kind === "property") {
        await createPropertyType(name);
      } else if (kind === "utility") {
        await createUtility(name);
        await refreshContent();
      } else {
        const latitude = lat.trim();
        const longitude = lng.trim();
        if ((latitude && !longitude) || (!latitude && longitude)) {
          setError("Enter both campus coordinates, or leave both blank.");
          setPending(false);
          return;
        }
        await createUniversity({
          name,
          ...(latitude && longitude
            ? { campus_lat: latitude, campus_lng: longitude }
            : {}),
        });
      }
      setName("");
      setLat("");
      setLng("");
      onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add that item.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[color-mix(in_srgb,var(--foreground)_28%,transparent)] px-4"
      onClick={onClose}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="catalog-add-title"
        className="w-full max-w-md border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-[var(--background)] p-5"
        onClick={(event) => event.stopPropagation()}
      >
        <h2
          id="catalog-add-title"
          className="font-[family-name:var(--font-display)] text-xl"
        >
          {title}
        </h2>
        <label className="mt-4 grid gap-1 font-[family-name:var(--font-sans)] text-sm">
          Name
          <input
            value={name}
            autoFocus
            onChange={(event) => setName(event.target.value)}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
          />
        </label>
        {kind === "university" ? (
          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <label className="grid gap-1 font-[family-name:var(--font-sans)] text-sm">
              Campus latitude
              <input
                value={lat}
                inputMode="decimal"
                onChange={(event) => setLat(event.target.value)}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
              />
            </label>
            <label className="grid gap-1 font-[family-name:var(--font-sans)] text-sm">
              Campus longitude
              <input
                value={lng}
                inputMode="decimal"
                onChange={(event) => setLng(event.target.value)}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
              />
            </label>
            <p className="font-[family-name:var(--font-sans)] text-xs text-[var(--muted)] sm:col-span-2">
              Distance filtering needs both coordinates.
            </p>
          </div>
        ) : null}
        {error ? (
          <p className="mt-3 font-[family-name:var(--font-sans)] text-sm text-red-700">
            {error}
          </p>
        ) : null}
        <div className="mt-4 flex gap-2">
          <button
            type="button"
            disabled={pending}
            onClick={() => void save()}
            className="rounded bg-[var(--accent)] px-3 py-1.5 font-[family-name:var(--font-sans)] text-sm text-white disabled:opacity-60"
          >
            {pending ? "Saving…" : "Add"}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="rounded border border-[var(--accent)] px-3 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
          >
            Cancel
          </button>
        </div>
      </div>
    </div>
  );
}
