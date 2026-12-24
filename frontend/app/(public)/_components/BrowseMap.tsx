"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Map as LeafletMap, Marker } from "leaflet";

import type { Listing } from "@/lib/listings";

/** Whole Kenya — default browse map frame (south-west → north-east). */
const KENYA_BOUNDS: [[number, number], [number, number]] = [
  [-4.8, 33.9],
  [5.0, 42.0],
];

/**
 * Closest default camera. A tight pin cluster must stay a neighbourhood view
 * so the group is visible, not a street-level zoom.
 */
const CLUSTER_MAX_ZOOM = 12;

export type BrowseMapPin = {
  id: string;
  lat: number;
  lng: number;
  rentLabel: string;
};

type Props = {
  listings: Listing[];
  activeListingId: string | null;
  onActiveChange: (listingId: string | null) => void;
  /** Browse origin for listing links (`?from=`). */
  browseFrom?: "student" | "general";
  /**
   * Changes when filters change. The camera fits pins only when this changes,
   * not when infinite scroll appends more listings.
   */
  fitKey?: string;
  className?: string;
  /** Bump when the panel becomes visible (e.g. mobile Map tab) so Leaflet recalculates size. */
  layoutKey?: string | number;
};

function fitMapToPins(
  map: LeafletMap,
  L: typeof import("leaflet"),
  pins: BrowseMapPin[],
) {
  if (pins.length === 0) {
    map.fitBounds(KENYA_BOUNDS, { padding: [12, 12] });
    return;
  }
  if (pins.length === 1) {
    map.setView([pins[0].lat, pins[0].lng], CLUSTER_MAX_ZOOM);
    return;
  }
  const bounds = L.latLngBounds(
    pins.map((pin) => [pin.lat, pin.lng] as [number, number]),
  );
  // pad() adds geographic margin around the cluster before the zoom cap.
  map.fitBounds(bounds.pad(0.45), {
    padding: [28, 28],
    maxZoom: CLUSTER_MAX_ZOOM,
  });
}

export function listingsToPins(listings: Listing[]): BrowseMapPin[] {
  const pins: BrowseMapPin[] = [];
  for (const listing of listings) {
    if (listing.lat == null || listing.lng == null) continue;
    const lat = Number(listing.lat);
    const lng = Number(listing.lng);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
    pins.push({
      id: listing.id,
      lat,
      lng,
      rentLabel: `KSh ${listing.rent_ksh.toLocaleString()}`,
    });
  }
  return pins;
}

function priceIconHtml(label: string, active: boolean): string {
  const bg = active ? "#2f6f5e" : "#1c2b24";
  const safe = label.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  return `<div class="nestfind-price-pin__label" style="
    background:${bg};
    color:#fff;
    font:600 12px/1.2 system-ui,sans-serif;
    padding:6px 10px;
    border-radius:999px;
    white-space:nowrap;
    box-shadow:0 1px 4px rgba(0,0,0,.25);
    border:2px solid #fff;
  ">${safe}</div>`;
}

function priceDivIcon(
  L: typeof import("leaflet"),
  label: string,
  active: boolean,
) {
  return L.divIcon({
    className: "nestfind-price-pin",
    html: priceIconHtml(label, active),
    iconSize: [120, 32],
    iconAnchor: [60, 32],
  });
}

export function BrowseMap({
  listings,
  activeListingId,
  onActiveChange,
  browseFrom,
  fitKey,
  className,
  layoutKey,
}: Props) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const markersRef = useRef<Map<string, Marker>>(new Map());
  const onActiveChangeRef = useRef(onActiveChange);
  onActiveChangeRef.current = onActiveChange;
  const browseFromRef = useRef(browseFrom);
  browseFromRef.current = browseFrom;
  const routerRef = useRef(router);
  routerRef.current = router;
  const [mapReady, setMapReady] = useState(false);
  /** Once someone moves the map, only a new search may move it again. */
  const movedByUserRef = useRef(false);

  const pins = useMemo(() => listingsToPins(listings), [listings]);
  const pinsRef = useRef(pins);
  pinsRef.current = pins;
  const pinKey = useMemo(
    () => pins.map((p) => `${p.id}:${p.lat}:${p.lng}:${p.rentLabel}`).join("|"),
    [pins],
  );

  useEffect(() => {
    let cancelled = false;

    async function setup() {
      const L = (await import("leaflet")).default;
      if (cancelled || !containerRef.current || mapRef.current) return;

      const map = L.map(containerRef.current, {
        scrollWheelZoom: false,
        attributionControl: true,
      });
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        maxZoom: 18,
      }).addTo(map);
      mapRef.current = map;
      const markMoved = () => {
        movedByUserRef.current = true;
      };
      containerRef.current.addEventListener("pointerdown", markMoved);
      containerRef.current.addEventListener("keydown", markMoved);
      requestAnimationFrame(() => {
        map.invalidateSize();
        if (!cancelled) setMapReady(true);
      });
    }

    void setup();

    return () => {
      cancelled = true;
      setMapReady(false);
      mapRef.current?.remove();
      mapRef.current = null;
      markersRef.current.clear();
    };
  }, []);

  useEffect(() => {
    if (!mapReady) return;
    let cancelled = false;

    async function syncMarkers() {
      const L = (await import("leaflet")).default;
      const map = mapRef.current;
      if (cancelled || !map) return;

      for (const marker of markersRef.current.values()) {
        marker.remove();
      }
      markersRef.current.clear();

      for (const pin of pins) {
        const marker = L.marker([pin.lat, pin.lng], {
          icon: priceDivIcon(L, pin.rentLabel, false),
        }).addTo(map);
        marker.on("mouseover", () => onActiveChangeRef.current(pin.id));
        marker.on("mouseout", () => onActiveChangeRef.current(null));
        marker.on("click", () => {
          onActiveChangeRef.current(pin.id);
          const from = browseFromRef.current;
          const path = from
            ? `/listings/${pin.id}?from=${from}`
            : `/listings/${pin.id}`;
          routerRef.current.push(path);
        });
        markersRef.current.set(pin.id, marker);
      }

      requestAnimationFrame(() => map.invalidateSize());
    }

    void syncMarkers();
    return () => {
      cancelled = true;
    };
  }, [mapReady, pinKey, pins]);

  useEffect(() => {
    if (!mapReady) return;
    const map = mapRef.current;
    if (!map) return;
    let cancelled = false;

    async function fit() {
      const L = (await import("leaflet")).default;
      if (cancelled || !map) return;
      map.invalidateSize();
      // Pins at filter time only. Infinite-scroll appends must not move the camera.
      fitMapToPins(map, L, pinsRef.current);
    }

    movedByUserRef.current = false;
    void fit();
    // On a phone the map starts hidden, without a size to fit the pins into.
    const observer = new ResizeObserver(() => {
      if (movedByUserRef.current) map.invalidateSize();
      else void fit();
    });
    observer.observe(map.getContainer());
    return () => {
      cancelled = true;
      observer.disconnect();
    };
  }, [fitKey, mapReady]);

  useEffect(() => {
    if (!mapReady) return;
    let cancelled = false;

    async function restyle() {
      const L = (await import("leaflet")).default;
      if (cancelled) return;
      for (const pin of pins) {
        const marker = markersRef.current.get(pin.id);
        if (!marker) continue;
        marker.setIcon(
          priceDivIcon(L, pin.rentLabel, pin.id === activeListingId),
        );
      }
    }

    void restyle();
    return () => {
      cancelled = true;
    };
  }, [activeListingId, mapReady, pins]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !mapReady) return;
    const id = requestAnimationFrame(() => map.invalidateSize());
    return () => cancelAnimationFrame(id);
  }, [className, layoutKey, mapReady, pinKey]);

  return (
    <div className={["flex h-full min-h-[20rem] flex-col", className].join(" ")}>
      <div
        ref={containerRef}
        className="min-h-[20rem] flex-1 overflow-hidden rounded-2xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--accent)_6%,white)]"
        role="presentation"
      />
      <p className="mt-2 font-[family-name:var(--font-sans)] text-xs text-[var(--muted)]">
        Pins show approximate areas until a viewing is scheduled.
        {listings.length > 0 && pins.length < listings.length
          ? ` Map shows ${pins.length} of ${listings.length} listings.`
          : ""}
      </p>
    </div>
  );
}
