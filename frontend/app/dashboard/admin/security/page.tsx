"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  listLoginCaps,
  lookupLoginCap,
  type LoginCapEntry,
  type LoginCapLookup,
} from "@/lib/security";
import { DashboardChrome } from "../../_components/ScoutUi";
import { AdminNav } from "../_components/AdminNav";
import { formatMoment } from "@/lib/dates";

function remainingWindow(windowEndsAt: string): string {
  const seconds = (new Date(windowEndsAt).getTime() - Date.now()) / 1000;
  if (!Number.isFinite(seconds) || seconds <= 0) return "window ended";
  if (seconds < 90) return "locked for under 2 min";
  if (seconds < 5400) return `locked for about ${Math.round(seconds / 60)} min`;
  return `locked for about ${Math.round(seconds / 3600)} h`;
}

function AdminSecurityBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [entries, setEntries] = useState<LoginCapEntry[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [lookup, setLookup] = useState<LoginCapLookup | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setEntries(await listLoginCaps());
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load login lockouts.",
      );
    } finally {
      setLoaded(true);
    }
  }, []);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  async function onLookup(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setLookup(null);
    try {
      setLookup(await lookupLoginCap(email.trim()));
      // The email is only needed for this request; do not keep it on screen.
      setEmail("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Lookup failed.");
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <DashboardChrome
        title="Admin — login lockouts"
        onLogout={() => void onLogout()}
        showBrandBar={false}
      >
        <AdminNav />
        <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Accounts at the login back-off cap. The owner recovers by resetting
          their password.
        </p>
        {user ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
            Signed in as <strong>{user.email}</strong>
          </p>
        ) : null}
        {error ? (
          <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
            {error}
          </p>
        ) : null}

        <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
          Login lockouts
        </h2>
        {loaded && entries.length === 0 && !error ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            No accounts are at the cap.
          </p>
        ) : (
          <ul className="mt-4 space-y-3 font-[family-name:var(--font-sans)] text-sm">
            {entries.map((entry) => (
              <li
                key={entry.key_prefix}
                className="rounded border border-[var(--muted)]/25 px-4 py-3"
              >
                <p>
                  Account <code>{entry.key_prefix}</code> · {entry.count}{" "}
                  failed attempts · back-off {Math.round(entry.backoff_s / 60)}{" "}
                  min · {remainingWindow(entry.window_ends_at)}
                  {entry.registered ? null : (
                    <span className="text-[var(--muted)]">
                      {" "}
                      · no account with this email
                    </span>
                  )}
                </p>
                <p className="mt-1 text-[var(--muted)]">
                  First seen {formatMoment(entry.first_seen)} ·
                  last seen {formatMoment(entry.last_seen)} ·
                  record expires {formatMoment(entry.expires_at)}
                </p>
              </li>
            ))}
          </ul>
        )}

        <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
          Look up an account
        </h2>
        <form
          onSubmit={(event) => void onLookup(event)}
          className="mt-4 flex max-w-xl flex-wrap items-end gap-3 font-[family-name:var(--font-sans)] text-sm"
        >
          <label className="flex flex-1 flex-col gap-1 text-[var(--muted)]">
            Account email
            <input
              type="email"
              required
              autoComplete="off"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2 text-[var(--foreground)]"
            />
          </label>
          <button
            type="submit"
            className="rounded bg-[var(--accent)] px-3 py-2 text-white"
          >
            Look up
          </button>
        </form>
        {lookup ? (
          <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
            Account <code>{lookup.key_prefix}</code>:{" "}
            {lookup.at_cap ? "at the cap." : "not at the cap."}
          </p>
        ) : null}
      </DashboardChrome>
    </div>
  );
}

export default function AdminSecurityPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminSecurityBody />
    </RequireAuth>
  );
}
