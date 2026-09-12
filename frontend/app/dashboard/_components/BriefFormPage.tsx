"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import { createSeekerBrief } from "@/lib/scouts";
import { DashboardChrome } from "./ScoutUi";

function BriefFormBody({ role }: { role: "seeker" | "student" }) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [budgetMin, setBudgetMin] = useState("15000");
  const [budgetMax, setBudgetMax] = useState("25000");
  const [areas, setAreas] = useState("");
  const [moveIn, setMoveIn] = useState("");
  const [wifi, setWifi] = useState(true);
  const [furnished, setFurnished] = useState(false);
  const [parking, setParking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    setUser(getStoredUser());
  }, []);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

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
    "mt-1 w-full rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2 font-[family-name:var(--font-sans)] text-sm";

  return (
    <DashboardChrome title="Housing brief" onLogout={() => void onLogout()}>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Tell us your budget and must-haves. A Nestfind scout will be assigned
        after admin review.
      </p>
      {user ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
      <form onSubmit={(e) => void onSubmit(e)} className="mt-8 space-y-4">
        <label className="block font-[family-name:var(--font-sans)] text-sm">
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
        <label className="block font-[family-name:var(--font-sans)] text-sm">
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
        <label className="block font-[family-name:var(--font-sans)] text-sm">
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
        <label className="block font-[family-name:var(--font-sans)] text-sm">
          Move-in date (optional)
          <input
            className={field}
            type="date"
            value={moveIn}
            onChange={(e) => setMoveIn(e.target.value)}
          />
        </label>
        <fieldset className="font-[family-name:var(--font-sans)] text-sm">
          <legend>Must-haves</legend>
          <label className="mt-2 flex items-center gap-2">
            <input
              type="checkbox"
              checked={wifi}
              onChange={(e) => setWifi(e.target.checked)}
            />
            WiFi
          </label>
          <label className="mt-2 flex items-center gap-2">
            <input
              type="checkbox"
              checked={furnished}
              onChange={(e) => setFurnished(e.target.checked)}
            />
            Furnished
          </label>
          <label className="mt-2 flex items-center gap-2">
            <input
              type="checkbox"
              checked={parking}
              onChange={(e) => setParking(e.target.checked)}
            />
            Parking
          </label>
        </fieldset>
        {error ? (
          <p className="font-[family-name:var(--font-sans)] text-sm text-red-700">
            {error}
          </p>
        ) : null}
        <div className="flex flex-wrap gap-3 pt-2">
          <button
            type="submit"
            disabled={pending}
            className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
          >
            {pending ? "Submitting…" : "Submit brief"}
          </button>
          <Link
            href={`/dashboard/${role}`}
            className="rounded border border-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-[var(--accent)]"
          >
            Cancel
          </Link>
        </div>
      </form>
    </DashboardChrome>
  );
}

export function BriefFormPage({ role }: { role: "seeker" | "student" }) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <BriefFormBody role={role} />
    </RequireAuth>
  );
}
