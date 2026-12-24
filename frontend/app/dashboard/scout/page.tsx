"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  attendViewing,
  GUARDIAN_UPDATE_OPTIONS,
  listScoutBriefs,
  scheduleViewing,
  SCOUT_STAGES,
  updateScoutBriefStage,
  VIEWING_LABELS,
  type GuardianUpdateCode,
  type ScoutBrief,
  type ScoutStage,
} from "@/lib/scouts";
import {
  BriefSummary,
  DashboardChrome,
  StageLogList,
  StageStepper,
} from "../_components/ScoutUi";
import { formatMoment } from "@/lib/dates";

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
  const [guardianUpdate, setGuardianUpdate] = useState<GuardianUpdateCode | "">(
    "",
  );
  const [stage, setStage] = useState<ScoutStage>("scouting");
  const [listingId, setListingId] = useState("");
  const [scheduledFor, setScheduledFor] = useState("");
  const [evidenceNotes, setEvidenceNotes] = useState<Record<string, string>>(
    {},
  );
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const selected = briefs.find((b) => b.id === selectedId) ?? null;

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const list = await listScoutBriefs();
      setBriefs(list);
      // Keep selection only if that brief is still assigned; do not auto-open the first.
      setSelectedId((prev) =>
        prev && list.some((b) => b.id === prev) ? prev : null,
      );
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
    setGuardianUpdate("");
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
        ...(guardianUpdate ? { guardian_update: guardianUpdate } : {}),
      });
      setBriefs((prev) => prev.map((b) => (b.id === updated.id ? updated : b)));
      setNotes("");
      setGuardianUpdate("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update stage.");
    } finally {
      setPending(false);
    }
  }

  async function onScheduleViewing(e: FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setPending(true);
    setError(null);
    try {
      await scheduleViewing(selected.id, {
        listing_id: listingId.trim(),
        scheduled_for: new Date(scheduledFor).toISOString(),
      });
      setListingId("");
      setScheduledFor("");
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not schedule viewing.",
      );
    } finally {
      setPending(false);
    }
  }

  async function onAttend(viewingId: string) {
    if (!selected) return;
    const note = (evidenceNotes[viewingId] ?? "").trim();
    if (note.length < 10) {
      setError("Attendance evidence must be at least 10 characters.");
      return;
    }
    setPending(true);
    setError(null);
    try {
      await attendViewing(selected.id, viewingId, note);
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not record attendance.",
      );
    } finally {
      setPending(false);
    }
  }

  const field =
    "mt-1 w-full rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2 font-[family-name:var(--font-sans)] text-sm";

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <DashboardChrome
        title="Scout dashboard"
        onLogout={() => void onLogout()}
        showBrandBar={false}
      >
      <div className="mt-3 max-w-2xl space-y-3 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        <p>
          Open an assigned brief to advance its stage, leave notes the client
          can see, and chat with them when you need to coordinate.
        </p>
        <dl className="space-y-2">
          <div>
            <dt className="font-medium text-[var(--foreground)]">
              Assigned briefs
            </dt>
            <dd>
              Your queue. Tap a row to open that brief’s detail. Nothing opens
              until you select one.
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[var(--foreground)]">
              Stage strip
            </dt>
            <dd>
              Progress for the selected brief: Housing brief → Scouting →
              Viewings → Negotiation → Documentation (then Completed). The filled
              step is current; earlier steps are done.
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[var(--foreground)]">
              Update stage
            </dt>
            <dd>
              Move the brief one stage at a time and add notes. Scouting cannot
              leave without a note. “(next)” marks the legal next stage.
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[var(--foreground)]">
              Chat with client
            </dt>
            <dd>
              Opens the brief chat to message the seeker or student (including
              sharing a map pin when needed).
            </dd>
          </div>
          <div>
            <dt className="font-medium text-[var(--foreground)]">Notes log</dt>
            <dd>
              Newest-first history of private operational notes on this brief.
              Guardians only see fixed status codes on the share page — never
              these notes.
            </dd>
          </div>
        </dl>
      </div>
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

      <div className="mt-10 grid gap-10 lg:grid-cols-[minmax(14rem,0.9fr)_minmax(0,1.4fr)] lg:items-start lg:gap-8">
        <section className="min-w-0">
          <h2 className="font-[family-name:var(--font-display)] text-xl">
            Assigned briefs
          </h2>
          {briefs.length === 0 ? (
            <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              No assigned briefs yet.
            </p>
          ) : (
            <ol className="mt-4 list-none space-y-2 font-[family-name:var(--font-sans)] text-sm">
              {briefs.map((b, index) => (
                <li key={b.id}>
                  <button
                    type="button"
                    onClick={() => setSelectedId(b.id)}
                    className={`flex w-full items-start gap-3 rounded border px-3 py-2 text-left ${
                      selectedId === b.id
                        ? "border-[var(--accent)] bg-[var(--accent)]/10"
                        : "border-[var(--muted)]/25"
                    }`}
                  >
                    <span
                      aria-hidden
                      className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-semibold ${
                        selectedId === b.id
                          ? "bg-[var(--accent)] text-white"
                          : "bg-[color-mix(in_srgb,var(--accent)_12%,transparent)] text-[var(--accent)]"
                      }`}
                    >
                      {index + 1}
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block capitalize text-[var(--foreground)]">
                        {b.current_stage}
                      </span>
                      <span className="mt-1 block text-[var(--muted)]">
                        {b.client_email} · {b.preferred_areas}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          )}
        </section>

        {selected ? (
          <section className="min-w-0">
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
                Private notes
                <textarea
                  className={field}
                  rows={4}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  placeholder="Operational notes for authorized staff and the client…"
                  maxLength={2000}
                />
                <span className="mt-0.5 block text-right font-[family-name:var(--font-sans)] text-xs text-[var(--muted)]">
                  {notes.length}/2000
                </span>
              </label>
              <label className="block font-[family-name:var(--font-sans)] text-sm">
                Guardian update (public share)
                <select
                  className={field}
                  value={guardianUpdate}
                  onChange={(e) =>
                    setGuardianUpdate(
                      (e.target.value || "") as GuardianUpdateCode | "",
                    )
                  }
                >
                  <option value="">No public update</option>
                  {GUARDIAN_UPDATE_OPTIONS.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="submit"
                disabled={pending}
                className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
              >
                {pending ? "Saving…" : "Save update"}
              </button>
            </form>
            {selected.current_stage === "viewings" ? (
              <section className="mt-8 space-y-4 border-t border-[var(--muted)]/20 pt-8">
                <h2 className="font-[family-name:var(--font-display)] text-xl">
                  Schedule viewing
                </h2>
                <form
                  onSubmit={(e) => void onScheduleViewing(e)}
                  className="space-y-3"
                >
                  <label className="block font-[family-name:var(--font-sans)] text-sm">
                    Published listing ID
                    <input
                      className={field}
                      value={listingId}
                      onChange={(e) => setListingId(e.target.value)}
                      required
                    />
                  </label>
                  <label className="block font-[family-name:var(--font-sans)] text-sm">
                    Scheduled for
                    <input
                      type="datetime-local"
                      className={field}
                      value={scheduledFor}
                      onChange={(e) => setScheduledFor(e.target.value)}
                      required
                    />
                  </label>
                  <button
                    type="submit"
                    disabled={pending}
                    className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
                  >
                    Schedule viewing
                  </button>
                </form>
                <ul className="space-y-4 font-[family-name:var(--font-sans)] text-sm">
                  {(selected.viewings ?? []).map((viewing) => (
                    <li
                      key={viewing.id}
                      className="border-t border-[var(--muted)]/20 pt-3"
                    >
                      <p>
                        {VIEWING_LABELS[viewing.status]} ·{" "}
                        {viewing.scheduled_for
                          ? formatMoment(viewing.scheduled_for)
                          : "unscheduled"}
                      </p>
                      {viewing.status === "scheduled" ? (
                        <div className="mt-2 space-y-2">
                          <textarea
                            className={field}
                            rows={2}
                            placeholder="Attendance evidence (≥10 characters)"
                            value={evidenceNotes[viewing.id] ?? ""}
                            onChange={(e) =>
                              setEvidenceNotes((prev) => ({
                                ...prev,
                                [viewing.id]: e.target.value,
                              }))
                            }
                          />
                          <button
                            type="button"
                            disabled={pending}
                            onClick={() => void onAttend(viewing.id)}
                            className="rounded border border-[var(--accent)] px-3 py-1 text-[var(--accent)] disabled:opacity-60"
                          >
                            Record attendance
                          </button>
                        </div>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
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
          </section>
        ) : briefs.length > 0 ? (
          <p className="min-w-0 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)] lg:pt-10">
            Select a brief to view progress, update the stage, and open chat.
          </p>
        ) : null}
      </div>

      <Link
        href="/"
        className="mt-10 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
      >
        Browse house listings by myself
      </Link>
      </DashboardChrome>
    </div>
  );
}

export default function ScoutDashboardPage() {
  return (
    <RequireAuth allowedRoles={["scout"]}>
      <ScoutDashboardBody />
    </RequireAuth>
  );
}
