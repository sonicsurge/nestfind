"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { RequireAuth } from "@/lib/require-auth";
import { createSeekerBrief } from "@/lib/scouts";

function BriefFormBody({ role }: { role: "seeker" | "student" }) {
  const router = useRouter();
  const [budgetMin, setBudgetMin] = useState("15000");
  const [budgetMax, setBudgetMax] = useState("25000");
  const [areas, setAreas] = useState("");
  const [moveIn, setMoveIn] = useState("");
  const [wifi, setWifi] = useState(true);
  const [furnished, setFurnished] = useState(false);
  const [parking, setParking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const min = Number(budgetMin);
    const max = Number(budgetMax);
    if (!areas.trim()) {
      setError("Preferred areas are required.");
      return;
    }
    if (!Number.isFinite(min) || !Number.isFinite(max) || max < min) {
      setError("Enter a valid budget range.");
      return;
    }
    setPending(true);
    try {
      const brief = await createSeekerBrief({
        budget_min_ksh: min,
        budget_max_ksh: max,
        preferred_areas: areas.trim(),
        must_haves: { wifi, furnished, parking, mode: role },
        move_in_date: moveIn || null,
      });
      router.push(`/dashboard/${role}/briefs/${brief.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit brief.");
    } finally {
      setPending(false);
    }
  }

  const field =
    "mt-2 w-full rounded-lg border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-[color-mix(in_srgb,var(--background)_88%,white)] px-3.5 py-2.5 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)] outline-none transition focus:border-[var(--accent)] focus:ring-2 focus:ring-[color-mix(in_srgb,var(--accent)_25%,transparent)]";
  const sectionLabel =
    "font-[family-name:var(--font-display)] text-xl tracking-tight text-[var(--foreground)]";
  const sectionHint =
    "mt-1 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]";
  const labelClass =
    "block font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)]";

  function FormActions() {
    return (
      <>
        <button
          type="submit"
          disabled={pending}
          form="brief-form"
          className="rounded-lg bg-[var(--accent)] px-5 py-2.5 font-[family-name:var(--font-sans)] text-sm font-medium text-white transition hover:opacity-90 disabled:opacity-60"
        >
          {pending ? "Submitting…" : "Submit brief"}
        </button>
        <Link
          href={`/dashboard/${role}`}
          className="rounded-lg border border-[var(--accent)] px-5 py-2.5 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)]"
        >
          Cancel
        </Link>
      </>
    );
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-28 pt-8 sm:px-6 sm:pb-12">
        <Link
          href="/"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
          Browse house listings by myself
        </Link>

        <h1 className="mt-8 font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] sm:text-4xl">
          Housing brief
        </h1>
        <p className="mt-3 max-w-xl font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Tell us your budget and must-haves. A Nestfind scout will be assigned
          after admin review.
        </p>

        <form
          id="brief-form"
          onSubmit={(e) => void onSubmit(e)}
          className="mt-10 space-y-12"
        >
          <section>
            <h2 className={sectionLabel}>Budget</h2>
            <p className={sectionHint}>Monthly rent range in Kenyan shillings.</p>
            <div className="mt-5 grid gap-5 sm:grid-cols-2">
              <label className={labelClass}>
                Budget min (KSh)
                <input
                  className={field}
                  type="number"
                  min={0}
                  value={budgetMin}
                  onChange={(e) => setBudgetMin(e.target.value)}
                  required
                />
              </label>
              <label className={labelClass}>
                Budget max (KSh)
                <input
                  className={field}
                  type="number"
                  min={0}
                  value={budgetMax}
                  onChange={(e) => setBudgetMax(e.target.value)}
                  required
                />
              </label>
            </div>
          </section>

          <section>
            <h2 className={sectionLabel}>Where &amp; when</h2>
            <p className={sectionHint}>
              Neighbourhoods you prefer and when you need to move.
            </p>
            <div className="mt-5 space-y-5">
              <label className={labelClass}>
                Preferred areas
                <textarea
                  className={field}
                  rows={3}
                  value={areas}
                  onChange={(e) => setAreas(e.target.value)}
                  placeholder="e.g. Kilimani, South B, near UoN"
                  required
                />
              </label>
              <label className={labelClass}>
                Move-in date{" "}
                <span className="text-[var(--muted)]">(optional)</span>
                <input
                  className={field}
                  type="date"
                  value={moveIn}
                  onChange={(e) => setMoveIn(e.target.value)}
                />
              </label>
            </div>
          </section>

          <section>
            <h2 className={sectionLabel}>Must-haves</h2>
            <p className={sectionHint}>
              Essentials the scout should treat as non-negotiable.
            </p>
            <fieldset className="mt-5 space-y-3 font-[family-name:var(--font-sans)] text-sm">
              <legend className="sr-only">Must-haves</legend>
              <label className="flex items-center gap-3">
                <input
                  type="checkbox"
                  checked={wifi}
                  onChange={(e) => setWifi(e.target.checked)}
                  className="size-4 accent-[var(--accent)]"
                />
                WiFi
              </label>
              <label className="flex items-center gap-3">
                <input
                  type="checkbox"
                  checked={furnished}
                  onChange={(e) => setFurnished(e.target.checked)}
                  className="size-4 accent-[var(--accent)]"
                />
                Furnished
              </label>
              <label className="flex items-center gap-3">
                <input
                  type="checkbox"
                  checked={parking}
                  onChange={(e) => setParking(e.target.checked)}
                  className="size-4 accent-[var(--accent)]"
                />
                Parking
              </label>
            </fieldset>
          </section>

          {error ? (
            <p className="font-[family-name:var(--font-sans)] text-sm text-red-700">
              {error}
            </p>
          ) : null}

          <div className="hidden flex-wrap gap-3 sm:flex">
            <FormActions />
          </div>
        </form>
      </main>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_92%,white)]/95 px-4 py-3 backdrop-blur-sm sm:hidden">
        <div className="mx-auto flex max-w-3xl gap-3">
          <FormActions />
        </div>
      </div>
    </div>
  );
}

export function BriefFormPage({ role }: { role: "seeker" | "student" }) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <BriefFormBody role={role} />
    </RequireAuth>
  );
}
