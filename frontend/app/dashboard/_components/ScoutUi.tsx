"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { EditableText } from "@/app/(public)/_components/EditableText";
import {
  PROMISE_BANNER,
  SCOUT_PROMISE_BANNER,
  SCOUT_STAGES,
  stageLabel,
  type ScoutBrief,
  type ScoutStage,
} from "@/lib/scouts";
import { formatDay, formatMoment } from "@/lib/dates";

const TRACKER_STAGES = SCOUT_STAGES.filter((s) => s.id !== "completed");

export function PromiseBanner({
  audience = "client",
  className = "mt-6",
}: {
  audience?: "client" | "scout";
  className?: string;
}) {
  return (
    <p
      role="status"
      className={`${className} border-l-4 border-[var(--accent)] bg-[var(--accent)]/8 px-3 py-2 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)]`}
    >
      <EditableText
        copyKey={
          audience === "scout"
            ? "shared.scout_promise_banner"
            : "shared.promise_banner"
        }
        fallback={audience === "scout" ? SCOUT_PROMISE_BANNER : PROMISE_BANNER}
      />
    </p>
  );
}

export function StageStepper({ current }: { current: ScoutStage }) {
  const currentIdx = SCOUT_STAGES.findIndex((s) => s.id === current);
  return (
    <div className="@container mt-8">
      <ol className="grid grid-cols-3 gap-2 @xl:grid-cols-5">
        {TRACKER_STAGES.map((stage, idx) => {
          const active = stage.id === current || (current === "completed" && idx === TRACKER_STAGES.length - 1);
          const done = currentIdx > idx || current === "completed";
          return (
            <li
              key={stage.id}
              className={`rounded px-2 py-2 @xl:px-3 font-[family-name:var(--font-sans)] text-sm ${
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
    </div>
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
        <p className="mt-2">Move-in: {formatDay(brief.move_in_date)}</p>
      ) : null}
      {brief.assigned_scout_email ? (
        <p className="mt-2">Scout: {brief.assigned_scout_email}</p>
      ) : (
        <p className="mt-2 text-[var(--muted)]">Scout not assigned yet.</p>
      )}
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
        let replyHref = chatHref;
        if (canChat && quote && chatHref) {
          const params = new URLSearchParams({
            quoteSource: "stage_log",
            quoteId: log.id,
          });
          replyHref = `${chatHref}?${params.toString()}`;
        }
        return (
          <li key={log.id} className="border-b border-[var(--muted)]/20 pb-3">
            <p className="text-xs text-[var(--muted)]">
              {formatMoment(log.created_at)} · {stageLabel(log.stage)}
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
