"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState, useTransition } from "react";

import {
  searchListings,
  type BrowseFilters,
  type BrowseMode,
  type BrowseResults,
} from "@/lib/browse";
import {
  fetchPropertyTypes,
  fetchUniversities,
  type PropertyType,
  type University,
} from "@/lib/listings";

const UTILITY_OPTIONS = [
  { key: "wifi", label: "Wi‑Fi" },
  { key: "water", label: "Water" },
  { key: "power", label: "Power" },
  { key: "garbage", label: "Garbage" },
];

const BADGE_OPTIONS = [
  { value: "", label: "Any badge" },
  { value: "verified_poster", label: "Verified poster" },
  { value: "student_verified", label: "Student verified" },
];

type Props = {
  mode: BrowseMode;
  initial: BrowseFilters;
};

function filtersFromForm(mode: BrowseMode, form: FormData): BrowseFilters {
  const utilities = form.getAll("utilities").map(String).filter(Boolean);
  return {
    mode,
    university_id: String(form.get("university_id") || ""),
    location: String(form.get("location") || ""),
    budget_min: String(form.get("budget_min") || ""),
    budget_max: String(form.get("budget_max") || ""),
    property_type: String(form.get("property_type") || ""),
    bedrooms: String(form.get("bedrooms") || ""),
    furnished: String(form.get("furnished") || ""),
    utilities,
    verification_badge: String(form.get("verification_badge") || ""),
    max_distance_km: String(form.get("max_distance_km") || ""),
  };
}

function badgeLabel(badge: string): string {
  if (badge === "verified_poster") return "Verified poster";
  if (badge === "student_verified") return "Student verified";
  return "";
}

export function BrowseSearch({ mode, initial }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [universities, setUniversities] = useState<University[]>([]);
  const [propertyTypes, setPropertyTypes] = useState<PropertyType[]>([]);
  const [results, setResults] = useState<BrowseResults | null>(null);
  const [error, setError] = useState("");
  const [selectedUtilities, setSelectedUtilities] = useState<string[]>(
    initial.utilities ?? [],
  );

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [unis, types] = await Promise.all([
          fetchUniversities(),
          fetchPropertyTypes(),
        ]);
        if (!cancelled) {
          setUniversities(unis);
          setPropertyTypes(types);
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to load filters.");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    startTransition(async () => {
      setError("");
      try {
        const data = await searchListings({ ...initial, mode });
        if (!cancelled) setResults(data);
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Search failed.");
          setResults(null);
        }
      }
    });
    return () => {
      cancelled = true;
    };
    // Re-run when URL-derived filters change.
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed by serialized filters
  }, [mode, JSON.stringify(initial)]);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    form.delete("utilities");
    for (const key of selectedUtilities) {
      form.append("utilities", key);
    }
    const next = filtersFromForm(mode, form);
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(next)) {
      if (key === "mode" || value == null || value === "") continue;
      if (Array.isArray(value)) {
        for (const item of value) params.append(key, item);
      } else {
        params.set(key, value);
      }
    }
    const qs = params.toString();
    router.push(`/browse/${mode}${qs ? `?${qs}` : ""}`);
  }

  const title = mode === "student" ? "Student housing" : "General browse";
  const subtitle =
    mode === "student"
      ? "Pick a university, then filter by distance and budget."
      : "Search by location, then refine with budget and amenities.";

  return (
    <main className="mx-auto max-w-5xl px-4 py-10 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] sm:text-4xl">
        {title}
      </h1>
      <p className="mt-2 max-w-2xl font-[family-name:var(--font-sans)] text-[var(--muted)]">
        {subtitle}
      </p>

      <form
        onSubmit={onSubmit}
        className="mt-8 grid gap-4 font-[family-name:var(--font-sans)] sm:grid-cols-2 lg:grid-cols-3"
      >
        {mode === "student" ? (
          <>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-[var(--muted)]">University</span>
              <select
                name="university_id"
                defaultValue={initial.university_id ?? ""}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
              >
                <option value="">Any university</option>
                {universities.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="text-[var(--muted)]">Max distance (km)</span>
              <input
                name="max_distance_km"
                type="number"
                min="0"
                step="0.5"
                defaultValue={initial.max_distance_km ?? ""}
                placeholder="e.g. 5"
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
              />
            </label>
          </>
        ) : (
          <label className="flex flex-col gap-1 text-sm sm:col-span-2">
            <span className="text-[var(--muted)]">Location</span>
            <input
              name="location"
              defaultValue={initial.location ?? ""}
              placeholder="e.g. Westlands, Kiambu"
              className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
            />
          </label>
        )}

        <label className="flex flex-col gap-1 text-sm">
          <span className="text-[var(--muted)]">Budget min (KSh)</span>
          <input
            name="budget_min"
            type="number"
            min="0"
            defaultValue={initial.budget_min ?? ""}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-[var(--muted)]">Budget max (KSh)</span>
          <input
            name="budget_max"
            type="number"
            min="0"
            defaultValue={initial.budget_max ?? ""}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-[var(--muted)]">Property type</span>
          <select
            name="property_type"
            defaultValue={initial.property_type ?? ""}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          >
            <option value="">Any type</option>
            {propertyTypes.map((t) => (
              <option key={t.id} value={t.slug}>
                {t.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-[var(--muted)]">Bedrooms</span>
          <input
            name="bedrooms"
            type="number"
            min="0"
            defaultValue={initial.bedrooms ?? ""}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-[var(--muted)]">Furnished</span>
          <select
            name="furnished"
            defaultValue={initial.furnished ?? ""}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          >
            <option value="">Any</option>
            <option value="true">Furnished</option>
            <option value="false">Unfurnished</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="text-[var(--muted)]">Verification</span>
          <select
            name="verification_badge"
            defaultValue={initial.verification_badge ?? ""}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          >
            {BADGE_OPTIONS.map((opt) => (
              <option key={opt.value || "any"} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </label>

        <fieldset className="sm:col-span-2 lg:col-span-3">
          <legend className="mb-2 text-sm text-[var(--muted)]">Utilities</legend>
          <div className="flex flex-wrap gap-3 text-sm">
            {UTILITY_OPTIONS.map((opt) => (
              <label key={opt.key} className="inline-flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={selectedUtilities.includes(opt.key)}
                  onChange={(e) => {
                    setSelectedUtilities((prev) =>
                      e.target.checked
                        ? [...prev, opt.key]
                        : prev.filter((k) => k !== opt.key),
                    );
                  }}
                />
                {opt.label}
              </label>
            ))}
          </div>
        </fieldset>

        <div className="sm:col-span-2 lg:col-span-3">
          <button
            type="submit"
            disabled={pending}
            className="rounded bg-[var(--accent)] px-5 py-2.5 text-white disabled:opacity-60"
          >
            {pending ? "Searching…" : "Apply filters"}
          </button>
        </div>
      </form>

      {error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}

      <section className="mt-10">
        <h2 className="font-[family-name:var(--font-display)] text-2xl tracking-tight">
          Results
          {results ? (
            <span className="ml-2 font-[family-name:var(--font-sans)] text-base text-[var(--muted)]">
              ({results.count})
            </span>
          ) : null}
        </h2>
        {!results && !error ? (
          <p className="mt-4 text-sm text-[var(--muted)]">Loading listings…</p>
        ) : null}
        {results && results.results.length === 0 ? (
          <p className="mt-4 text-sm text-[var(--muted)]">
            No published listings match these filters.
          </p>
        ) : null}
        <ul className="mt-6 divide-y divide-[color-mix(in_srgb,var(--accent)_15%,transparent)]">
          {results?.results.map((listing) => {
            const photo = listing.photos[0]?.url;
            const badge = badgeLabel(listing.verification_badge);
            return (
              <li key={listing.id} className="py-5">
                <Link
                  href={`/listings/${listing.id}`}
                  className="group flex flex-col gap-4 sm:flex-row"
                >
                  <div className="h-40 w-full shrink-0 overflow-hidden bg-[color-mix(in_srgb,var(--accent)_12%,white)] sm:h-28 sm:w-40">
                    {photo ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={photo}
                        alt=""
                        className="h-full w-full object-cover transition duration-300 group-hover:scale-[1.03]"
                      />
                    ) : (
                      <div className="flex h-full items-center justify-center text-xs text-[var(--muted)]">
                        No photo
                      </div>
                    )}
                  </div>
                  <div className="min-w-0 flex-1 font-[family-name:var(--font-sans)]">
                    <p className="truncate text-lg text-[var(--foreground)] group-hover:text-[var(--accent)]">
                      {listing.title}
                    </p>
                    <p className="mt-1 text-sm text-[var(--muted)]">
                      {listing.location_text} · {listing.property_type.name}
                    </p>
                    <p className="mt-2 text-base text-[var(--foreground)]">
                      KSh {listing.rent_ksh.toLocaleString()} / month
                      {listing.move_in_total != null &&
                      listing.move_in_total !== listing.rent_ksh
                        ? ` · Move-in KSh ${listing.move_in_total.toLocaleString()}`
                        : ""}
                      {listing.bedrooms > 0
                        ? ` · ${listing.bedrooms} bed`
                        : " · Bedsitter"}
                      {listing.is_furnished ? " · Furnished" : ""}
                    </p>
                    {listing.pin_precision === "approximate" ? (
                      <p className="mt-1 text-xs text-[var(--muted)]">
                        Approximate location
                      </p>
                    ) : null}
                    {badge ? (
                      <p className="mt-1 text-xs uppercase tracking-wide text-[var(--accent)]">
                        {badge}
                      </p>
                    ) : null}
                  </div>
                </Link>
              </li>
            );
          })}
        </ul>
      </section>
    </main>
  );
}
