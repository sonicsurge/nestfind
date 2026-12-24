"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { RequireAuth } from "@/lib/require-auth";
import {
  confirmViewing,
  createOrRotateBriefShare,
  getSeekerBrief,
  revokeBriefShare,
  VIEWING_LABELS,
  type BriefShareLink,
  type ScoutBrief,
} from "@/lib/scouts";
import {
  BriefSummary,
  PromiseBanner,
  StageLogList,
  StageStepper,
} from "./ScoutUi";
import { formatMoment } from "@/lib/dates";

function ParentSharePanel({ briefId }: { briefId: string }) {
  const [share, setShare] = useState<BriefShareLink | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function createOrRotate() {
    setBusy(true);
    setError(null);
    setMessage(null);
    setCopied(false);
    try {
      const link = await createOrRotateBriefShare(briefId);
      setShare(link);
      setMessage(
        share
          ? "New link generated. The previous link no longer works."
          : "Share link ready — copy and send to a parent or guardian.",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create link.");
    } finally {
      setBusy(false);
    }
  }

  async function onRevoke() {
    setBusy(true);
    setError(null);
    setMessage(null);
    setCopied(false);
    try {
      await revokeBriefShare(briefId);
      setShare(null);
      setMessage("Share link revoked.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not revoke link.");
    } finally {
      setBusy(false);
    }
  }

  async function onCopy() {
    if (!share) return;
    try {
      await navigator.clipboard.writeText(share.url);
      setCopied(true);
      setMessage("Link copied.");
    } catch {
      setError("Could not copy — select the link and copy manually.");
    }
  }

  return (
    <section className="mt-10 border-t border-[var(--muted)]/20 pt-8">
      <h2 className="font-[family-name:var(--font-display)] text-xl">
        Share with parent/guardian
      </h2>
      <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Create a read-only link so someone can review this brief without an
        account. Links expire after 30 days; you can revoke or regenerate anytime.
      </p>
      {error ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-red-700">
          {error}
        </p>
      ) : null}
      {message ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]">
          {message}
        </p>
      ) : null}
      {share ? (
        <div className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          <label className="block text-xs text-[var(--muted)]" htmlFor="share-url">
            Share link
          </label>
          <input
            id="share-url"
            readOnly
            value={share.url}
            className="mt-1 w-full rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2 text-sm"
          />
          <p className="mt-2 text-xs text-[var(--muted)]">
            Expires {formatMoment(share.expires_at)}
          </p>
        </div>
      ) : null}
      <div className="mt-4 flex flex-wrap gap-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => void createOrRotate()}
          className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-white disabled:opacity-60"
        >
          {share ? "Regenerate link" : "Create share link"}
        </button>
        {share ? (
          <>
            <button
              type="button"
              disabled={busy}
              onClick={() => void onCopy()}
              className="rounded border border-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] disabled:opacity-60"
            >
              {copied ? "Copied" : "Copy link"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void onRevoke()}
              className="rounded border border-red-700 px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-red-700 disabled:opacity-60"
            >
              Revoke
            </button>
          </>
        ) : null}
      </div>
    </section>
  );
}

function TrackerBody({
  role,
  briefId,
}: {
  role: "seeker" | "student";
  briefId: string;
}) {
  const [brief, setBrief] = useState<ScoutBrief | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setBrief(await getSeekerBrief(briefId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tracker.");
    }
  }, [briefId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const title =
    brief?.preferred_areas?.trim() || "Housing brief";

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:px-6">
        <Link
          href="/"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
          Browse house listings by myself
        </Link>

        <h1 className="mt-8 font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] sm:text-4xl">
          {title}
        </h1>
        <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Live progress for your scout-assisted search.
        </p>

        <PromiseBanner />
        {error ? (
          <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700">
            {error}
          </p>
        ) : null}
        {brief ? (
          <>
            <StageStepper current={brief.current_stage} />
            <BriefSummary brief={brief} />
            {(brief.viewings ?? []).length > 0 ? (
              <section className="mt-8 border-t border-[var(--muted)]/20 pt-8">
                <h2 className="font-[family-name:var(--font-display)] text-xl">
                  Viewings
                </h2>
                <ul className="mt-4 space-y-3 font-[family-name:var(--font-sans)] text-sm">
                  {(brief.viewings ?? []).map((viewing) => (
                    <li key={viewing.id}>
                      <p>
                        {VIEWING_LABELS[viewing.status]}
                        {viewing.scheduled_for
                          ? ` · ${formatMoment(viewing.scheduled_for)}`
                          : ""}
                      </p>
                      {viewing.status === "attended" ? (
                        <button
                          type="button"
                          disabled={confirmingId === viewing.id}
                          onClick={() => {
                            setConfirmingId(viewing.id);
                            void confirmViewing(brief.id, viewing.id)
                              .then(() => refresh())
                              .catch((err) =>
                                setError(
                                  err instanceof Error
                                    ? err.message
                                    : "Could not confirm viewing.",
                                ),
                              )
                              .finally(() => setConfirmingId(null));
                          }}
                          className="mt-2 rounded bg-[var(--accent)] px-3 py-1 text-white disabled:opacity-60"
                        >
                          Confirm accompanied viewing
                        </button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </section>
            ) : null}
            <ParentSharePanel briefId={brief.id} />
            <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
              Scout notes
            </h2>
            <StageLogList
              brief={brief}
              chatHref={
                brief.assigned_scout
                  ? `/dashboard/${role}/briefs/${brief.id}/chat`
                  : undefined
              }
            />
            {brief.assigned_scout ? (
              <Link
                href={`/dashboard/${role}/briefs/${brief.id}/chat`}
                className="mt-4 inline-flex rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-white"
              >
                Chat with scout
              </Link>
            ) : null}
          </>
        ) : !error ? (
          <p className="mt-6 font-[family-name:var(--font-sans)] text-[var(--muted)]">
            Loading…
          </p>
        ) : null}
        <div className="mt-10 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => void refresh()}
            className="rounded border border-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
          >
            Refresh
          </button>
          <Link
            href={`/dashboard/${role}`}
            className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-sm text-white"
          >
            Back to dashboard
          </Link>
        </div>
      </main>
    </div>
  );
}

export function BriefTrackerPage({
  role,
  briefId,
}: {
  role: "seeker" | "student";
  briefId: string;
}) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <TrackerBody role={role} briefId={briefId} />
    </RequireAuth>
  );
}
