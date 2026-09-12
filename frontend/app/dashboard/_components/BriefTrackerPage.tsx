"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  createOrRotateBriefShare,
  getSeekerBrief,
  revokeBriefShare,
  type BriefShareLink,
  type ScoutBrief,
} from "@/lib/scouts";
import {
  BriefSummary,
  DashboardChrome,
  PromiseBanner,
  StageLogList,
  StageStepper,
} from "./ScoutUi";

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
            Expires {new Date(share.expires_at).toLocaleString()}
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
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [brief, setBrief] = useState<ScoutBrief | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      setBrief(await getSeekerBrief(briefId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load tracker.");
    }
  }, [briefId]);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <DashboardChrome title="Brief tracker" onLogout={() => void onLogout()}>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Live progress for your scout-assisted search.
      </p>
      {user ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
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
          <ParentSharePanel briefId={brief.id} />
          <h2 className="mt-10 font-[family-name:var(--font-display)] text-xl">
            Scout notes
          </h2>
          <StageLogList brief={brief} />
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
    </DashboardChrome>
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
