"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { ListingPublicView } from "@/app/(public)/listings/[id]/ListingPublicView";
import {
  approveListing,
  getAdminListing,
  rejectListing,
  statusLabel,
  type Listing,
} from "@/lib/listings";
import { RequireAuth } from "@/lib/require-auth";

function AdminListingDetailBody() {
  const router = useRouter();
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";

  const [listing, setListing] = useState<Listing | null>(null);
  const [rejectReason, setRejectReason] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [studentEligibleOverride, setStudentEligibleOverride] = useState(false);
  const [studentEligibilityReason, setStudentEligibilityReason] = useState("");
  const [checklist, setChecklist] = useState({
    photos_match_description: false,
    rent_plausible: false,
    location_matches_area: false,
    visibility_correct: false,
  });
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const refresh = useCallback(async () => {
    if (!id) return;
    setError(null);
    try {
      setListing(await getAdminListing(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load listing.");
      setListing(null);
    }
  }, [id]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function onApprove() {
    if (!id) return;
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await approveListing(id, {
        checklist,
        override_reason: overrideReason,
        ...(studentEligibleOverride
          ? {
              student_eligible_override: true,
              student_eligibility_reason: studentEligibilityReason,
            }
          : {}),
      });
      setMessage("Listing approved and published.");
      router.push("/dashboard/admin/listings");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed.");
    } finally {
      setPending(false);
    }
  }

  async function onReject() {
    if (!id) return;
    const reason = rejectReason.trim();
    if (reason.length < 3) {
      setError("Rejection reason must be at least 3 characters.");
      return;
    }
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await rejectListing(id, reason);
      setMessage("Listing rejected.");
      router.push("/dashboard/admin/listings");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-12 pt-8 sm:px-6 lg:pt-10">
        <Link
          href="/dashboard/admin/listings"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          Pending queue
        </Link>

        <div className="mt-6 space-y-2 font-[family-name:var(--font-sans)]">
          {listing ? (
            <p className="text-sm text-[var(--muted)]">
              Status: {statusLabel(listing.status)}
            </p>
          ) : (
            <p className="text-sm text-[var(--muted)]">Loading listing…</p>
          )}
          {error ? (
            <p className="text-sm text-red-700" role="alert">
              {error}
            </p>
          ) : null}
          {message ? (
            <p className="text-sm text-[var(--accent)]">{message}</p>
          ) : null}
        </div>

        {listing ? (
          <div className="mt-6">
            <ListingPublicView listing={listing} variant="poster-preview" />
          </div>
        ) : null}

        {listing && listing.status === "pending_review" ? (
          <section className="mt-12 border-t border-[color-mix(in_srgb,var(--accent)_14%,transparent)] pt-10">
            <h2 className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]">
              Moderate listing
            </h2>
            <p className="mt-2 max-w-2xl font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              Check that photos match the description, rent is plausible, and
              the location matches the area label before you publish.
            </p>
            {listing.public_text_findings?.length ? (
              <div className="mt-4 rounded border border-amber-500/50 bg-amber-50 p-4 font-[family-name:var(--font-sans)] text-sm text-amber-900">
                <p className="font-semibold">Public-text disclosure review required</p>
                <p className="mt-1">
                  Detected: {listing.public_text_findings.map((finding) => `${finding.category} in ${finding.field}`).join(", ")}. Approval needs a specific override reason.
                </p>
              </div>
            ) : null}
            {(listing.visibility === "student" || listing.visibility === "both") ? (
              <div className="mt-4 space-y-3 rounded border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] p-4 font-[family-name:var(--font-sans)] text-sm">
                <p className="text-[var(--muted)]">
                  Student visibility requires a Student Verified poster or an
                  admin eligibility mark with reason (Trust §4.3).
                </p>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={studentEligibleOverride}
                    onChange={(event) =>
                      setStudentEligibleOverride(event.target.checked)
                    }
                    disabled={pending}
                  />
                  Mark student-eligible (admin override)
                </label>
                {studentEligibleOverride ? (
                  <label className="flex flex-col gap-1">
                    <span className="text-xs text-[var(--muted)]">
                      Eligibility reason (required)
                    </span>
                    <input
                      className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2"
                      value={studentEligibilityReason}
                      onChange={(e) =>
                        setStudentEligibilityReason(e.target.value)
                      }
                      placeholder="Why is this listing student-eligible?"
                      disabled={pending}
                    />
                  </label>
                ) : null}
              </div>
            ) : null}
            <fieldset className="mt-5 grid gap-2 font-[family-name:var(--font-sans)] text-sm">
              <legend className="font-medium text-[var(--foreground)]">Moderation checklist</legend>
              {[
                ["photos_match_description", "Photos match the description"],
                ["rent_plausible", "Rent is plausible and not bait pricing"],
                ["location_matches_area", "Location matches the public area label"],
                ["visibility_correct", "General/student visibility is correct"],
              ].map(([key, label]) => (
                <label key={key} className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={checklist[key as keyof typeof checklist]}
                    onChange={(event) => setChecklist((current) => ({ ...current, [key]: event.target.checked }))}
                    disabled={pending}
                  />
                  {label}
                </label>
              ))}
            </fieldset>
            <div className="mt-6 flex max-w-3xl flex-wrap items-end gap-3 font-[family-name:var(--font-sans)] text-sm">
              <button
                type="button"
                disabled={pending}
                onClick={() => void onApprove()}
                className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
              >
                Approve
              </button>
              <label className="flex min-w-[14rem] flex-1 flex-col gap-1">
                <span className="text-xs text-[var(--muted)]">Public-text override reason (only when flagged)</span>
                <input
                  className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2"
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  placeholder="Why is this safe to publish?"
                  disabled={pending}
                />
              </label>
              <label className="flex min-w-[14rem] flex-1 flex-col gap-1">
                <span className="text-xs text-[var(--muted)]">Reject reason</span>
                <input
                  className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2"
                  value={rejectReason}
                  onChange={(e) => setRejectReason(e.target.value)}
                  placeholder="Why reject?"
                  disabled={pending}
                />
              </label>
              <button
                type="button"
                disabled={pending}
                onClick={() => void onReject()}
                className="rounded border border-red-700 px-4 py-2 text-red-700 disabled:opacity-60"
              >
                Reject
              </button>
            </div>
          </section>
        ) : null}
      </main>
    </div>
  );
}

export default function AdminListingDetailPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminListingDetailBody />
    </RequireAuth>
  );
}
