"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  listScoutBriefs,
  updateScoutBriefStage,
  SCOUT_STAGES,
  type ScoutBrief,
  type ScoutStage,
} from "@/lib/scouts";
import {
  BriefSummary,
  DashboardChrome,
  PromiseBanner,
  StageLogList,
  StageStepper,
} from "../_components/ScoutUi";

function nextStage(current: ScoutStage): ScoutStage | null {
  const idx = SCOUT_STAGES.findIndex((s) => s.id === current);
  if (idx < 0 || idx >= SCOUT_STAGES.length - 1) return null;
  return SCOUT_STAGES[idx + 1].id;
}

function ScoutDashboardBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [briefs, setBriefs] = useState<ScoutBrief[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [notes, setNotes] = useState("");
  const [stage, setStage] = useState<ScoutStage>("scouting");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const selected = briefs.find((b) => b.id === selectedId) ?? null;

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const list = await listScoutBriefs();
      setBriefs(list);
      setSelectedId((prev) => {
        if (prev && list.some((b) => b.id === prev)) return prev;
        return list[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load briefs.");
    }
  }, []);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  useEffect(() => {
    if (!selected) return;
    setStage(selected.current_stage);
    setNotes("");
  }, [selected]);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  async function onUpdate(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setPending(true);
    setError(null);
    try {
      const updated = await updateScoutBriefStage(selected.id, {
        stage,
        notes,
      });
      setBriefs((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
      setNotes("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update stage.");
    } finally {
      setPending(false);
    }
  }

  const field =
    "mt-1 w-full rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2 font-[family-name:var(--font-sans)] text-sm";

  return (
    <DashboardChrome title="Scout dashboard" onLogout={() => void onLogout()}>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Update assigned briefs with notes and stage advances.
      </p>
      {user ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
      <PromiseBanner audience="scout" />
      {error ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
        Assigned briefs
      </h2>
      {briefs.length === 0 ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          No assigned briefs yet.
        </p>
      ) : (
        <ul className="mt-4 space-y-2 font-[family-name:var(--font-sans)] text-sm">
          {briefs.map((b) => (
            <li key={b.id}>
              <button
                type="button"
                onClick={() => setSelectedId(b.id)}
                className={`w-full rounded border px-3 py-2 text-left ${
                  selectedId === b.id
                    ? "border-[var(--accent)] bg-[var(--accent)]/10"
                    : "border-[var(--muted)]/25"
                }`}
              >
                <span className="capitalize">{b.current_stage}</span>
                <span className="mt-1 block text-[var(--muted)]">
                  {b.client_email} · {b.preferred_areas}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {selected ? (
        <>
          <StageStepper current={selected.current_stage} />
          <BriefSummary brief={selected} />
          <form
            onSubmit={(e) => void onUpdate(e)}
            className="mt-8 space-y-4 border-t border-[var(--muted)]/20 pt-8"
          >
            <h2 className="font-[family-name:var(--font-display)] text-xl">
              Update stage
            </h2>
            <label className="block font-[family-name:var(--font-sans)] text-sm">
              Stage
              <select
                className={field}
                value={stage}
                onChange={(e) => setStage(e.target.value as ScoutStage)}
              >
                {SCOUT_STAGES.filter((s) => s.id !== "brief").map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                    {nextStage(selected.current_stage) === s.id
                      ? " (next)"
                      : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="block font-[family-name:var(--font-sans)] text-sm">
              Notes
              <textarea
                className={field}
                rows={4}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Scouting notes, viewing log, negotiated terms…"
              />
            </label>
            <button
              type="submit"
              disabled={pending}
              className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
            >
              {pending ? "Saving…" : "Save update"}
            </button>
          </form>
          <Link
            href={`/dashboard/scout/briefs/${selected.id}/chat`}
            className="mt-4 inline-flex rounded border border-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
          >
            Chat with client
          </Link>
          <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
            Notes log
          </h2>
          <StageLogList
            brief={selected}
            chatHref={`/dashboard/scout/briefs/${selected.id}/chat`}
          />
        </>
      ) : null}
      <p className="mt-10 font-[family-name:var(--font-sans)] text-sm">
        <Link href="/" className="text-[var(--accent)] underline">
          Home
        </Link>
      </p>
    </DashboardChrome>
  );
}

export default function ScoutDashboardPage() {
  return (
    <RequireAuth allowedRoles={["scout"]}>
      <ScoutDashboardBody />
    </RequireAuth>
  );
}
