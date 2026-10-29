"use client";

import {
  useEffect,
  useId,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
} from "react";

import { lockBodyScroll, unlockBodyScroll } from "@/lib/body-scroll-lock";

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

function roundCoord(value: number): number {
  return Math.round(value * 1e6) / 1e6;
}
function validLatitude(value: number): boolean {
  return Number.isFinite(value) && value >= -90 && value <= 90;
}
function validLongitude(value: number): boolean {
  return Number.isFinite(value) && value >= -180 && value <= 180;
}

/** Private coordinates never leave the browser to a map or geocoder. */
export function ChatLocationPicker({
  open,
  pending = false,
  onClose,
  onSend,
}: Props) {
  const titleId = useId();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const [lat, setLat] = useState("");
  const [lng, setLng] = useState("");
  const [label, setLabel] = useState("");
  const [geoPending, setGeoPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    lockBodyScroll();
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      unlockBodyScroll();
    };
  }, [open, onClose]);

  useEffect(() => {
    if (!open) {
      setLat("");
      setLng("");
      setLabel("");
      setError(null);
      setGeoPending(false);
    }
  }, [open]);

  function trapFocus(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Tab" || !dialogRef.current) return;
    const nodes = [
      ...dialogRef.current.querySelectorAll<HTMLElement>(
        "button:not([disabled]), input:not([disabled])",
      ),
    ];
    if (!nodes.length) return;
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

  async function locateMe() {
    setError(null);
    setGeoPending(true);
    try {
      const position = await new Promise<GeolocationPosition>(
        (resolve, reject) => {
          if (!navigator.geolocation) {
            reject(new Error("Location is not available in this browser."));
            return;
          }
          navigator.geolocation.getCurrentPosition(resolve, reject, {
            enableHighAccuracy: true,
            timeout: 15000,
            maximumAge: 0,
          });
        },
      );
      setLat(String(roundCoord(position.coords.latitude)));
      setLng(String(roundCoord(position.coords.longitude)));
      if (!label.trim()) setLabel("Current location");
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Could not get your current location.",
      );
    } finally {
      setGeoPending(false);
    }
  }

  async function send() {
    const latitude = Number(lat);
    const longitude = Number(lng);
    if (!validLatitude(latitude) || !validLongitude(longitude)) {
      setError(
        "Enter a latitude from -90 to 90 and a longitude from -180 to 180.",
      );
      return;
    }
    setError(null);
    try {
      await onSend({
        lat: roundCoord(latitude),
        lng: roundCoord(longitude),
        label: label.trim() || "Shared location",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send location.");
    }
  }

  if (!open) return null;
  const busy = pending || geoPending;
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
        onClick={(event) => event.stopPropagation()}
        onKeyDown={trapFocus}
        className="w-full max-w-lg rounded-3xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_96%,white)] shadow-lg"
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
              Use your device location or enter coordinates manually. Private
              chat locations are not sent to a map provider.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-9 w-9 items-center justify-center rounded-full text-xl text-[var(--muted)]"
          >
            ×
          </button>
        </div>
        <div className="space-y-3 px-5 py-4 font-[family-name:var(--font-sans)]">
          <button
            type="button"
            onClick={() => void locateMe()}
            disabled={busy}
            className="w-full rounded-xl border border-[var(--accent)] px-3.5 py-2.5 text-sm text-[var(--accent)] disabled:opacity-60"
          >
            {geoPending ? "Getting location…" : "Use my current location"}
          </button>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-sm text-[var(--muted)]">
              Latitude
              <input
                inputMode="decimal"
                value={lat}
                onChange={(event) => setLat(event.target.value)}
                placeholder="-1.286389"
                className="mt-1 w-full rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2 text-[var(--foreground)]"
              />
            </label>
            <label className="text-sm text-[var(--muted)]">
              Longitude
              <input
                inputMode="decimal"
                value={lng}
                onChange={(event) => setLng(event.target.value)}
                placeholder="36.817223"
                className="mt-1 w-full rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2 text-[var(--foreground)]"
              />
            </label>
          </div>
          <label className="block text-sm text-[var(--muted)]">
            Label (optional)
            <input
              value={label}
              onChange={(event) => setLabel(event.target.value)}
              maxLength={255}
              placeholder="Meeting point"
              className="mt-1 w-full rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2 text-[var(--foreground)]"
            />
          </label>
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
            onClick={() => void send()}
            disabled={busy}
            className="rounded-xl bg-[var(--accent)] px-4 py-2.5 text-sm text-white disabled:opacity-60"
          >
            {pending ? "Sending…" : "Send location"}
          </button>
        </div>
      </div>
    </div>
  );
}
