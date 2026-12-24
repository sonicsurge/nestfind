"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import { EditableText } from "@/app/(public)/_components/EditableText";
import { LinkedListingBlock } from "@/app/dashboard/_components/ScoutUi";
import { COPY } from "@/lib/content-defaults";
import {
  SCOUT_STAGES,
  fetchPublicBriefShare,
  type PublicBriefShare,
  type ScoutStage,
} from "@/lib/scouts";
import { formatDay, formatMoment } from "@/lib/dates";

const MUST_HAVE_LABELS: Record<string, string> = {
  wifi: "Wi-Fi",
  furnished: "Furnished",
  parking: "Parking",
};

const HIDDEN_MUST_HAVE_KEYS = new Set([
  "listing_id",
  "listing_title",
  "mode",
]);

function stageLabel(stage: ScoutStage): string {
  return SCOUT_STAGES.find((s) => s.id === stage)?.label ?? stage;
}

export default function PublicBriefSharePage() {
  const params = useParams<{ token: string }>();
  const token = params.token;
  const [data, setData] = useState<PublicBriefShare | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const payload = await fetchPublicBriefShare(token);
        if (!cancelled) setData(payload);
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Share link not found or expired.",
          );
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  if (error) {
    return (
      <main className="mx-auto w-full min-h-full max-w-3xl px-4 py-12 font-[family-name:var(--font-sans)] sm:px-6 lg:py-16">
        <p className="text-red-700">{error}</p>
        <p className="mt-4 text-sm text-[var(--muted)]">
          Ask the Nestfind client for a new share link if you still need access.
        </p>
        <Link
          href="/"
          className="mt-6 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
          Back to Nestfind
        </Link>
      </main>
    );
  }

  if (!data) {
    return (
      <main className="mx-auto w-full min-h-full max-w-3xl px-4 py-12 font-[family-name:var(--font-sans)] text-[var(--muted)] sm:px-6 lg:py-16">
        Loading shared brief…
      </main>
    );
  }

  const mustHaveEntries = Object.entries(data.must_haves || {}).filter(
    ([key, v]) =>
      !HIDDEN_MUST_HAVE_KEYS.has(key) && v != null && v !== false && v !== "",
  );
  const linked = data.linked_listing;

  return (
    <main className="mx-auto w-full min-h-full max-w-3xl px-4 py-12 font-[family-name:var(--font-sans)] sm:px-6 lg:py-16">
      <p className="text-xs uppercase tracking-wide text-[var(--muted)]">
        Shared housing brief
      </p>
      <h1 className="mt-2 font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">
        Parent / guardian view
      </h1>
      <p className="mt-3 text-sm text-[var(--muted)]">
        Read-only summary. No Nestfind account required.
      </p>

      <p
        role="status"
        className="mt-6 border-l-4 border-[var(--accent)] bg-[var(--accent)]/8 px-4 py-3 text-sm"
      >
        <EditableText
          copyKey="shared.promise_banner"
          fallback={COPY.promiseBanner}
        />
      </p>

      <section className="mt-8">
        <h2 className="font-[family-name:var(--font-display)] text-xl">
          Progress
        </h2>
        <p className="mt-2 text-sm">
          Current stage: <strong>{stageLabel(data.current_stage)}</strong>
        </p>
      </section>

      <section className="mt-8 space-y-2 text-sm">
        <h2 className="font-[family-name:var(--font-display)] text-xl">
          Brief summary
        </h2>
        {linked ? (
          <LinkedListingBlock
            title={linked.title}
            coverUrl={linked.cover_url}
          />
        ) : null}
        <p>
          Budget:{" "}
          <strong>
            KSh {data.budget_min_ksh.toLocaleString()}–
            {data.budget_max_ksh.toLocaleString()}
          </strong>
        </p>
        <p>Preferred areas: {data.preferred_areas}</p>
        {data.move_in_date ? <p>Move-in: {formatDay(data.move_in_date)}</p> : null}
        {mustHaveEntries.length ? (
          <ul className="mt-2 list-inside list-disc text-[var(--muted)]">
            {mustHaveEntries.map(([key, value]) => (
              <li key={key}>
                {MUST_HAVE_LABELS[key] ?? key}
                {value === true ? "" : `: ${String(value)}`}
              </li>
            ))}
          </ul>
        ) : null}
      </section>

      {data.guardian_update_text ? (
        <section className="mt-8 text-sm">
          <h2 className="font-[family-name:var(--font-display)] text-xl">Update</h2>
          <p className="mt-2 text-[var(--muted)]">{data.guardian_update_text}</p>
        </section>
      ) : null}
      <section className="mt-8 text-sm">
        <h2 className="font-[family-name:var(--font-display)] text-xl">
          Scout
        </h2>
        {data.scout.display_name ? (
          <p className="mt-2">{data.scout.display_name}</p>
        ) : (
          <p className="mt-2 text-[var(--muted)]">Scout not assigned yet.</p>
        )}
      </section>


      {data.expires_at ? (
        <p className="mt-10 text-xs text-[var(--muted)]">
          This link expires {formatMoment(data.expires_at)}.
        </p>
      ) : null}
    </main>
  );
}
