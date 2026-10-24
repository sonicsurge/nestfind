"use client";

import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";
import type { Map as LeafletMap, Marker } from "leaflet";

import { lockBodyScroll, unlockBodyScroll } from "@/lib/body-scroll-lock";

const NAIROBI: [number, number] = [-1.286389, 36.817223];
const DEFAULT_ZOOM = 12;

type NominatimHit = {
  display_name: string;
  lat: string;
  lon: string;
};

type Props = {
  open: boolean;
  pending?: boolean;
  onClose: () => void;
  onSend: (input: {
    lat: number;
    lng: number;
    label: string;
  }) => void | Promise<void>;
};

/** Match chat API DecimalField(max_digits=9, decimal_places=6). */
function roundCoord(value: number): number {
  return Math.round(value * 1e6) / 1e6;
}

function geolocationErrorMessage(err: unknown): string {
  if (!navigator.geolocation) {
    return "Location is not available in this browser.";
  }
  if (
    err &&
    typeof err === "object" &&
    "code" in err &&
    typeof (err as GeolocationPositionError).code === "number"
  ) {
    const code = (err as GeolocationPositionError).code;
    if (code === 1) {
      return "Location permission was denied. Allow location for this site in your browser settings, or drop a pin on the map.";
    }
    if (code === 2) {
      return "Your device could not determine a position. Try again or drop a pin on the map.";
    }
    if (code === 3) {
      return "Location request timed out. Try again or drop a pin on the map.";
    }
  }
  if (err instanceof Error && err.message) return err.message;
  return "Could not get your current location. Drop a pin on the map instead.";
}

export function ChatLocationPicker({
  open,
  pending = false,
  onClose,
  onSend,
}: Props) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<LeafletMap | null>(null);
  const markerRef = useRef<Marker | null>(null);

  const [query, setQuery] = useState("");
  const [hits, setHits] = useState<NominatimHit[]>([]);
  const [searching, setSearching] = useState(false);
  const [geoPending, setGeoPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pin, setPin] = useState<{
    lat: number;
    lng: number;
    label: string;
  } | null>(null);
  const [mapReady, setMapReady] = useState(false);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    }
    document.addEventListener("keydown", onKeyDown);
    lockBodyScroll();
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      unlockBodyScroll();
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!open) {
      setQuery("");
      setHits([]);
      setError(null);
      setPin(null);
      setSearching(false);
      setGeoPending(false);
      setMapReady(false);
      return;
    }
    let cancelled = false;

    async function setup() {
      const L = (await import("leaflet")).default;
      if (cancelled || !mapContainerRef.current || mapRef.current) return;

      // Default marker icon paths break under bundlers; use a simple div pin.
      const icon = L.divIcon({
        className: "nestfind-chat-location-pin",
        html: `<div style="
          width:18px;height:18px;border-radius:50% 50% 50% 0;
          background:#2f6f5e;border:2px solid #fff;
          transform:rotate(-45deg);
          box-shadow:0 1px 4px rgba(0,0,0,.35);
        "></div>`,
        iconSize: [18, 18],
        iconAnchor: [9, 18],
      });

      const map = L.map(mapContainerRef.current, {
        scrollWheelZoom: true,
        attributionControl: true,
      });
      L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
        maxZoom: 19,
      }).addTo(map);
      map.setView(NAIROBI, DEFAULT_ZOOM);

      const marker = L.marker(NAIROBI, { icon, draggable: true }).addTo(map);
      marker.on("dragend", () => {
        const { lat, lng } = marker.getLatLng();
        setPin((prev) => ({
          lat,
          lng,
          label: prev?.label || "Pinned location",
        }));
      });
      map.on("click", (e: { latlng: { lat: number; lng: number } }) => {
        marker.setLatLng(e.latlng);
        setPin((prev) => ({
          lat: e.latlng.lat,
          lng: e.latlng.lng,
          label: prev?.label || "Pinned location",
        }));
      });

      markerRef.current = marker;
      mapRef.current = map;
      setPin({
        lat: NAIROBI[0],
        lng: NAIROBI[1],
        label: "Pinned location",
      });
      requestAnimationFrame(() => {
        map.invalidateSize();
        if (!cancelled) setMapReady(true);
      });
    }

    void setup();

    return () => {
      cancelled = true;
      mapRef.current?.remove();
      mapRef.current = null;
      markerRef.current = null;
    };
  }, [open]);

  useEffect(() => {
    if (!open || !mapReady || !pin) return;
    const map = mapRef.current;
    const marker = markerRef.current;
    if (!map || !marker) return;
    const current = marker.getLatLng();
    if (
      Math.abs(current.lat - pin.lat) > 1e-7 ||
      Math.abs(current.lng - pin.lng) > 1e-7
    ) {
      marker.setLatLng([pin.lat, pin.lng]);
      map.setView([pin.lat, pin.lng], Math.max(map.getZoom(), 15));
    }
  }, [open, mapReady, pin]);

  function onDialogKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Tab" || !dialogRef.current) return;
    const nodes = [
      ...dialogRef.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([type="hidden"]), select, textarea',
      ),
    ].filter((el) => !el.hasAttribute("disabled") && el.tabIndex !== -1);
    if (nodes.length === 0) return;
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  async function useCurrentLocation() {
    setError(null);
    setGeoPending(true);
    try {
      const pos = await new Promise<GeolocationPosition>((resolve, reject) => {
        if (!navigator.geolocation) {
          reject(new Error("Location is not available in this browser."));
          return;
        }
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: true,
          timeout: 15000,
          maximumAge: 0,
        });
      });
      const next = {
        lat: pos.coords.latitude,
        lng: pos.coords.longitude,
        label: "Current location",
      };
      setPin(next);
      markerRef.current?.setLatLng([next.lat, next.lng]);
      mapRef.current?.setView([next.lat, next.lng], 16);
    } catch (err) {
      setError(geolocationErrorMessage(err));
    } finally {
      setGeoPending(false);
    }
  }

  async function onSearch(e: FormEvent) {
    e.preventDefault();
    const q = query.trim();
    if (!q) return;
    setSearching(true);
    setError(null);
    setHits([]);
    try {
      const url = new URL("https://nominatim.openstreetmap.org/search");
      url.searchParams.set("format", "json");
      url.searchParams.set("q", q);
      url.searchParams.set("limit", "5");
      url.searchParams.set("countrycodes", "ke");
      const res = await fetch(url.toString(), {
        headers: {
          Accept: "application/json",
          // Nominatim usage policy: identify the application.
          "Accept-Language": "en",
        },
      });
      if (!res.ok) {
        throw new Error("Place search failed. Try again.");
      }
      const data = (await res.json()) as NominatimHit[];
      setHits(Array.isArray(data) ? data : []);
      if (!data?.length) {
        setError("No places found. Try a different search.");
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Place search failed. Try again.",
      );
    } finally {
      setSearching(false);
    }
  }

  function selectHit(hit: NominatimHit) {
    const lat = Number(hit.lat);
    const lng = Number(hit.lon);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return;
    const label =
      hit.display_name.split(",").slice(0, 2).join(",").trim() ||
      hit.display_name;
    setPin({ lat, lng, label });
    setHits([]);
    setQuery(label);
    setError(null);
  }

  async function confirmSend() {
    if (!pin || pending) return;
    setError(null);
    try {
      await onSend({
        lat: roundCoord(pin.lat),
        lng: roundCoord(pin.lng),
        label: pin.label || "Pinned location",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send location.");
    }
  }

  if (!open) return null;

  const busy = pending || geoPending || searching;

  return (
    <div
      className="fixed inset-0 z-[1100] flex items-end justify-center bg-[color-mix(in_srgb,var(--foreground)_45%,transparent)] p-4 backdrop-blur-[2px] sm:items-center"
      onClick={onClose}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="relative flex max-h-[min(92vh,40rem)] w-full max-w-lg flex-col overflow-hidden rounded-3xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_96%,white)] shadow-lg"
        onClick={(event) => event.stopPropagation()}
        onKeyDown={onDialogKeyDown}
      >
        <div className="flex items-start justify-between gap-3 border-b border-[color-mix(in_srgb,var(--accent)_14%,transparent)] px-5 py-4">
          <div>
            <h2
              id={titleId}
              className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]"
            >
              Share location
            </h2>
            <p className="mt-1 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              Use your current position or search and drop a pin.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[var(--muted)] transition hover:bg-[color-mix(in_srgb,var(--accent)_10%,transparent)] hover:text-[var(--foreground)]"
          >
            <span aria-hidden className="text-xl leading-none">
              ×
            </span>
          </button>
        </div>

        <div className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-5 py-4 font-[family-name:var(--font-sans)]">
          <button
            type="button"
            onClick={() => void useCurrentLocation()}
            disabled={busy}
            className="rounded-xl border border-[var(--accent)] px-3.5 py-2.5 text-sm text-[var(--accent)] disabled:opacity-60"
          >
            {geoPending ? "Getting location…" : "Use my current location"}
          </button>

          <form onSubmit={(e) => void onSearch(e)} className="flex gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search a place (e.g. Kilimani)"
              className="min-w-0 flex-1 rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              disabled={busy || !query.trim()}
              className="rounded-xl bg-[var(--accent)] px-3.5 py-2.5 text-sm text-white disabled:opacity-60"
            >
              {searching ? "…" : "Search"}
            </button>
          </form>

          {hits.length > 0 ? (
            <ul className="max-h-32 overflow-y-auto rounded-xl border border-[color-mix(in_srgb,var(--accent)_14%,transparent)]">
              {hits.map((hit) => (
                <li key={`${hit.lat},${hit.lon},${hit.display_name}`}>
                  <button
                    type="button"
                    className="w-full truncate px-3 py-2 text-left text-sm hover:bg-[color-mix(in_srgb,var(--accent)_10%,transparent)]"
                    onClick={() => selectHit(hit)}
                  >
                    {hit.display_name}
                  </button>
                </li>
              ))}
            </ul>
          ) : null}

          <div
            ref={mapContainerRef}
            className="min-h-[14rem] flex-1 overflow-hidden rounded-2xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--accent)_6%,white)]"
            role="presentation"
          />

          {pin ? (
            <p className="text-xs text-[var(--muted)]">
              Pin: {pin.lat.toFixed(5)}, {pin.lng.toFixed(5)}
              {pin.label ? ` · ${pin.label}` : ""}
            </p>
          ) : (
            <p className="text-xs text-[var(--muted)]">
              Tap the map or drag the pin to choose a spot.
            </p>
          )}

          {error ? (
            <p className="text-sm text-red-700" role="alert">
              {error}
            </p>
          ) : null}
        </div>

        <div className="flex justify-end gap-2 border-t border-[color-mix(in_srgb,var(--accent)_14%,transparent)] px-5 py-4">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl px-3.5 py-2.5 text-sm text-[var(--muted)]"
          >
            Cancel
          </button>
          <button
            type="button"
            onClick={() => void confirmSend()}
            disabled={!pin || pending || geoPending}
            className="rounded-xl bg-[var(--accent)] px-4 py-2.5 text-sm text-white disabled:opacity-60"
          >
            {pending ? "Sending…" : "Send location"}
          </button>
        </div>
      </div>
    </div>
  );
}
