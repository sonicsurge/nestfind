"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import {
  PROMISE_BANNER,
  SCOUT_PROMISE_BANNER,
  SCOUT_STAGES,
  type ScoutBrief,
  type ScoutStage,
} from "@/lib/scouts";

const TRACKER_STAGES = SCOUT_STAGES.filter((s) => s.id !== "completed");

export function PromiseBanner({
  audience = "client",
  className = "mt-6",
}: {
  audience?: "client" | "scout";
  className?: string;
}) {
  const copy = audience === "scout" ? SCOUT_PROMISE_BANNER : PROMISE_BANNER;
  return (
    <p
      role="status"
      className={`${className} border-l-4 border-[var(--accent)] bg-[var(--accent)]/8 px-3 py-2 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)]`}
    >
      {copy}
    </p>
  );
}

export function StageStepper({ current }: { current: ScoutStage }) {
  const currentIdx = SCOUT_STAGES.findIndex((s) => s.id === current);
  return (
    <ol className="mt-8 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:gap-2">
      {TRACKER_STAGES.map((stage, idx) => {
        const active = stage.id === current || (current === "completed" && idx === TRACKER_STAGES.length - 1);
        const done = currentIdx > idx || current === "completed";
        return (
          <li
            key={stage.id}
            className={`flex-1 rounded px-3 py-2 font-[family-name:var(--font-sans)] text-sm ${
              active
                ? "bg-[var(--accent)] text-white"
                : done
                  ? "border border-[var(--accent)] text-[var(--accent)]"
                  : "border border-[var(--muted)]/30 text-[var(--muted)]"
            }`}
          >
            <span className="block text-xs opacity-80">{idx + 1}</span>
            {stage.label}
          </li>
        );
      })}
    </ol>
  );
}

export function LinkedListingBlock({
  title,
  coverUrl,
}: {
  title: string;
  coverUrl: string | null;
}) {
  return (
    <div className="mb-4 overflow-hidden rounded-xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--background)_88%,white)]">
      {coverUrl ? (
        // eslint-disable-next-line @next/next/no-img-element -- remote/media URLs from API
        <img
          src={coverUrl}
          alt={title}
          className="aspect-[16/10] w-full object-cover"
        />
      ) : null}
      <p className="px-3 py-2.5 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)]">
        <span className="text-[var(--muted)]">Listing · </span>
        <strong>{title}</strong>
      </p>
    </div>
  );
}

export function BriefSummary({ brief }: { brief: ScoutBrief }) {
  const linked = brief.linked_listing;
  const fallbackTitle =
    typeof brief.must_haves?.listing_title === "string"
      ? brief.must_haves.listing_title
      : null;
  const listingTitle = linked?.title || fallbackTitle;
  const coverUrl = linked?.cover_url ?? null;
  return (
    <div className="mt-6 font-[family-name:var(--font-sans)] text-sm">
      {listingTitle ? (
        <LinkedListingBlock title={listingTitle} coverUrl={coverUrl} />
      ) : null}
      <p>
        Budget:{" "}
        <strong>
          KSh {brief.budget_min_ksh.toLocaleString()}–
          {brief.budget_max_ksh.toLocaleString()}
        </strong>
      </p>
      <p className="mt-2">Areas: {brief.preferred_areas}</p>
      {brief.move_in_date ? (
        <p className="mt-2">Move-in: {brief.move_in_date}</p>
      ) : null}
      {brief.assigned_scout_email ? (
        <p className="mt-2">Scout: {brief.assigned_scout_email}</p>
      ) : (
        <p className="mt-2 text-[var(--muted)]">Scout not assigned yet.</p>
      )}
      {brief.lease_confirmed ? (
        <p className="mt-2 text-[var(--accent)]">Lease confirmed</p>
      ) : null}
      {brief.payment_allowed && brief.service_fee_quoted_ksh != null ? (
        <p className="mt-2">
          Service fee quote: KSh {brief.service_fee_quoted_ksh.toLocaleString()}
          {brief.service_fee_paid ? " (paid)" : " (unpaid)"}
        </p>
      ) : null}
      {!brief.payment_allowed ? (
        <p className="mt-2 text-[var(--muted)]">
          Service fee collection is locked until viewings.
        </p>
      ) : null}
    </div>
  );
}

export function StageLogList({
  brief,
  chatHref,
}: {
  brief: ScoutBrief;
  /** When set and a scout is assigned, show Reply in chat on each note. */
  chatHref?: string;
}) {
  const canChat = Boolean(chatHref && brief.assigned_scout);
  if (!brief.stage_logs.length) {
    return (
      <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        No notes yet.
      </p>
    );
  }
  return (
    <ul className="mt-6 space-y-3 font-[family-name:var(--font-sans)] text-sm">
      {[...brief.stage_logs].reverse().map((log) => {
        const quote = (log.notes || "").trim();
        const quoteFrom = (log.updated_by_email || "").trim();
        let replyHref = chatHref;
        if (canChat && quote && chatHref) {
          const params = new URLSearchParams({
            quote: quote.slice(0, 400),
          });
          if (quoteFrom) params.set("quoteFrom", quoteFrom);
          replyHref = `${chatHref}?${params.toString()}`;
        }
        return (
          <li key={log.id} className="border-b border-[var(--muted)]/20 pb-3">
            <p className="text-xs text-[var(--muted)]">
              {new Date(log.created_at).toLocaleString()} · {log.stage}
              {log.updated_by_email ? ` · ${log.updated_by_email}` : ""}
            </p>
            <p className="mt-1">{log.notes || "—"}</p>
            {canChat && replyHref ? (
              <Link
                href={replyHref}
                className="mt-2 inline-flex text-xs font-medium text-[var(--accent)] underline"
              >
                Reply in chat
              </Link>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

export function DashboardChrome({
  title,
  children,
  onLogout,
  showBrandBar = true,
}: {
  title: string;
  children: ReactNode;
  onLogout: () => void;
  /** When false, omit Nestfind/Log out (page already has PublicHeader). */
  showBrandBar?: boolean;
}) {
  return (
    <main
      className={`mx-auto flex w-full max-w-3xl flex-col px-4 py-12 sm:px-6 ${
        showBrandBar ? "min-h-screen" : "flex-1"
      }`}
    >
      {showBrandBar ? (
        <div className="flex items-center justify-between gap-4">
          <Link
            href="/"
            className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]"
          >
            Nestfind
          </Link>
          <button
            type="button"
            onClick={onLogout}
            className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
          >
            Log out
          </button>
        </div>
      ) : null}
      <h1
        className={`font-[family-name:var(--font-display)] text-3xl tracking-tight ${
          showBrandBar ? "mt-10" : "mt-0"
        }`}
      >
        {title}
      </h1>
      {children}
    </main>
  );
}
