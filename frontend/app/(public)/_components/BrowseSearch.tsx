"use client";

import dynamic from "next/dynamic";
import { useRouter } from "next/navigation";
import {
  FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useTransition,
} from "react";

import { CatalogAddDialog, type CatalogAddKind } from "@/app/(public)/_components/CatalogAddDialog";
import { EditableText } from "@/app/(public)/_components/EditableText";
import { ListingCard } from "@/app/(public)/_components/ListingCard";
import { toUserFacingFetchError } from "@/lib/api";
import { COPY } from "@/lib/content-defaults";
import { useIsAdmin, useUtilityOptions } from "@/lib/content-hooks";
import {
  searchListings,
  type BrowseFilters,
  type BrowseMode,
} from "@/lib/browse";
import {
  fetchPropertyTypes,
  fetchUniversities,
  type Listing,
  type PropertyType,
  type University,
} from "@/lib/listings";

const PAGE_SIZE = 12;

const BrowseMap = dynamic(
  () =>
    import("@/app/(public)/_components/BrowseMap").then((m) => m.BrowseMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex min-h-[20rem] items-center justify-center rounded-2xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Loading map…
      </div>
    ),
  },
);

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

function haversineKm(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number,
): number {
  const toRad = (d: number) => (d * Math.PI) / 180;
  const r = 6371;
  const dLat = toRad(lat2 - lat1);
  const dLng = toRad(lng2 - lng1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLng / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

export function BrowseSearch({ mode, initial }: Props) {
  const router = useRouter();
  const [pending, startTransition] = useTransition();
  const [universities, setUniversities] = useState<University[]>([]);
  const [propertyTypes, setPropertyTypes] = useState<PropertyType[]>([]);
  const [listings, setListings] = useState<Listing[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [page, setPage] = useState(1);
  const [hasLoaded, setHasLoaded] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [retryToken, setRetryToken] = useState(0);
  const [activeListingId, setActiveListingId] = useState<string | null>(null);
  const [mobileView, setMobileView] = useState<"list" | "map">("list");
  const [selectedUtilities, setSelectedUtilities] = useState<string[]>(
    initial.utilities ?? [],
  );
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const loadingMoreRef = useRef(false);
  const [catalogReload, setCatalogReload] = useState(0);
  const [addKind, setAddKind] = useState<CatalogAddKind | null>(null);
  const isAdmin = useIsAdmin();
  const utilityOptions = useUtilityOptions();

  const filterKey = useMemo(() => JSON.stringify({ ...initial, mode }), [initial, mode]);

  const selectedUniversity = useMemo(() => {
    if (mode !== "student" || !initial.university_id) return null;
    return universities.find((u) => u.id === initial.university_id) ?? null;
  }, [mode, initial.university_id, universities]);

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
          setError(toUserFacingFetchError(err, "Failed to load filters."));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [retryToken, catalogReload]);

  useEffect(() => {
    let cancelled = false;
    setListings([]);
    setTotalCount(0);
    setPage(1);
    setHasLoaded(false);
    setActiveListingId(null);
    startTransition(async () => {
      setError("");
      try {
        const data = await searchListings({
          ...initial,
          mode,
          page: "1",
          page_size: String(PAGE_SIZE),
        });
        if (!cancelled) {
          setListings(data.results);
          setTotalCount(data.count);
          setPage(1);
          setHasLoaded(true);
        }
      } catch (err) {
        if (!cancelled) {
          setError(toUserFacingFetchError(err, "Search failed."));
          setListings([]);
          setTotalCount(0);
          setHasLoaded(true);
        }
      }
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- keyed by serialized filters
  }, [filterKey, retryToken]);

  const loadMore = useCallback(async () => {
    if (loadingMoreRef.current) return;
    if (!hasLoaded || error) return;
    if (listings.length >= totalCount) return;
    const nextPage = page + 1;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    try {
      const data = await searchListings({
        ...initial,
        mode,
        page: String(nextPage),
        page_size: String(PAGE_SIZE),
      });
      setListings((prev) => {
        const seen = new Set(prev.map((l) => l.id));
        const appended = data.results.filter((l) => !seen.has(l.id));
        return [...prev, ...appended];
      });
      setTotalCount(data.count);
      setPage(nextPage);
    } catch (err) {
      setError(toUserFacingFetchError(err, "Could not load more listings."));
    } finally {
      loadingMoreRef.current = false;
      setLoadingMore(false);
    }
  }, [hasLoaded, error, listings.length, totalCount, page, initial, mode]);

  useEffect(() => {
    const node = sentinelRef.current;
    if (!node) return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          void loadMore();
        }
      },
      { root: null, rootMargin: "240px", threshold: 0 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [loadMore, listings.length, mobileView]);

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

  function distanceFor(listing: Listing): number | null {
    if (!selectedUniversity) return null;
    if (
      selectedUniversity.campus_lat == null ||
      selectedUniversity.campus_lng == null ||
      listing.lat == null ||
      listing.lng == null
    ) {
      return null;
    }
    const lat1 = Number(selectedUniversity.campus_lat);
    const lng1 = Number(selectedUniversity.campus_lng);
    const lat2 = Number(listing.lat);
    const lng2 = Number(listing.lng);
    if (![lat1, lng1, lat2, lng2].every(Number.isFinite)) return null;
    return haversineKm(lat1, lng1, lat2, lng2);
  }

  const titleKey = mode === "student" ? "browse.student_title" : "browse.general_title";
  const titleFallback = mode === "student" ? COPY.studentPageTitle : COPY.generalTitle;
  const subtitleKey =
    mode === "student" ? "browse.student_subtitle" : "browse.general_subtitle";
  const subtitleFallback =
    mode === "student" ? COPY.studentPageSubtitle : COPY.generalSubtitle;

  const reachedEnd = hasLoaded && listings.length > 0 && listings.length >= totalCount;

  return (
    <main className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] sm:text-4xl">
        <EditableText copyKey={titleKey} fallback={titleFallback} />
      </h1>
      <p className="mt-2 max-w-2xl font-[family-name:var(--font-sans)] text-[var(--muted)]">
        <EditableText copyKey={subtitleKey} fallback={subtitleFallback} />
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
                onChange={(event) => {
                  if (event.target.value === "__add__") {
                    event.target.value = initial.university_id ?? "";
                    setAddKind("university");
                  }
                }}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
              >
                <option value="">Any university</option>
                {universities.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.name}
                  </option>
                ))}
                {isAdmin ? <option value="__add__">Add…</option> : null}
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
            onChange={(event) => {
              if (event.target.value === "__add__") {
                event.target.value = initial.property_type ?? "";
                setAddKind("property");
              }
            }}
            className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/60 px-3 py-2"
          >
            <option value="">Any type</option>
            {propertyTypes.map((t) => (
              <option key={t.id} value={t.slug}>
                {t.name}
              </option>
            ))}
            {isAdmin ? <option value="__add__">Add…</option> : null}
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
          <div className="flex flex-wrap items-center gap-3 text-sm">
            {utilityOptions.map((opt) => (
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
            {isAdmin ? (
              <button
                type="button"
                aria-label="Add utility"
                onClick={() => setAddKind("utility")}
                className="inline-flex h-7 w-7 items-center justify-center rounded border border-[color-mix(in_srgb,var(--accent)_35%,transparent)] text-[var(--accent)]"
              >
                <svg aria-hidden viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="1.75">
                  <path d="M12 5v14M5 12h14" />
                </svg>
              </button>
            ) : null}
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
      <CatalogAddDialog
        key={addKind ?? "closed"}
        kind={addKind}
        onClose={() => setAddKind(null)}
        onSaved={() => {
          setAddKind(null);
          setCatalogReload((value) => value + 1);
        }}
      />

      {error ? (
        <div className="mt-6 flex flex-wrap items-center gap-3 font-[family-name:var(--font-sans)]">
          <p className="text-sm text-red-700">{error}</p>
          <button
            type="button"
            onClick={() => setRetryToken((n) => n + 1)}
            className="rounded border border-[var(--accent)] px-3 py-1.5 text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)]"
          >
            Retry
          </button>
        </div>
      ) : null}

      <section className="mt-10">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <h2 className="font-[family-name:var(--font-display)] text-2xl tracking-tight">
            Results
            {hasLoaded ? (
              <span className="ml-2 font-[family-name:var(--font-sans)] text-base text-[var(--muted)]">
                ({totalCount})
              </span>
            ) : null}
          </h2>
          {listings.length > 0 ? (
            <div
              className="inline-flex rounded-full border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] p-0.5 font-[family-name:var(--font-sans)] text-sm lg:hidden"
              role="group"
              aria-label="Results view"
            >
              <button
                type="button"
                onClick={() => setMobileView("list")}
                className={[
                  "rounded-full px-3 py-1.5 transition",
                  mobileView === "list"
                    ? "bg-[var(--accent)] text-white"
                    : "text-[var(--muted)]",
                ].join(" ")}
              >
                List
              </button>
              <button
                type="button"
                onClick={() => setMobileView("map")}
                className={[
                  "rounded-full px-3 py-1.5 transition",
                  mobileView === "map"
                    ? "bg-[var(--accent)] text-white"
                    : "text-[var(--muted)]",
                ].join(" ")}
              >
                Map
              </button>
            </div>
          ) : null}
        </div>

        {!hasLoaded && !error ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            Loading listings…
          </p>
        ) : null}
        {hasLoaded && totalCount === 0 && !error ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No published listings match these filters.
          </p>
        ) : null}

        {listings.length > 0 ? (
          <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1.35fr)_minmax(18rem,1fr)] lg:items-start">
            <div
              className={
                mobileView === "map" ? "hidden lg:block" : "block"
              }
            >
              <ul className="grid grid-cols-1 gap-4">
                {listings.map((listing) => (
                  <ListingCard
                    key={listing.id}
                    listing={listing}
                    browseFrom={mode}
                    highlighted={activeListingId === listing.id}
                    onHoverChange={setActiveListingId}
                    distanceKm={distanceFor(listing)}
                  />
                ))}
              </ul>
              <div ref={sentinelRef} className="h-8 w-full" aria-hidden />
              {loadingMore ? (
                <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
                  Loading more…
                </p>
              ) : null}
              {reachedEnd ? (
                <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
                  End of results
                </p>
              ) : null}
            </div>

            <div
              className={[
                "lg:sticky lg:top-20 lg:h-[calc(100vh-7rem)]",
                mobileView === "list" ? "hidden lg:block" : "block",
              ].join(" ")}
            >
              <BrowseMap
                listings={listings}
                activeListingId={activeListingId}
                onActiveChange={setActiveListingId}
                browseFrom={mode}
                fitKey={filterKey}
                layoutKey={mobileView}
                className="h-full min-h-[24rem] lg:min-h-0"
              />
            </div>
          </div>
        ) : null}
      </section>
    </main>
  );
}
