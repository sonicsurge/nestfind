"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { ListingPublicView } from "@/app/(public)/listings/[id]/ListingPublicView";
import { getStoredUser, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  cancelListingEdit,
  fetchMyListing,
  fetchPosterPropertyTypes,
  propertyTypeLabel,
  fetchUniversities,
  statusLabel,
  submitListing,
  updateListing,
  uploadListingPhoto,
  type Listing,
  type PropertyType,
  type University,
} from "@/lib/listings";

function ListingDetailBody() {
  const params = useParams();
  const id = String(params.id);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [listing, setListing] = useState<Listing | null>(null);
  const [types, setTypes] = useState<PropertyType[]>([]);
  const [universities, setUniversities] = useState<University[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [propertyTypeId, setPropertyTypeId] = useState("");
  const [rent, setRent] = useState("");
  const [deposit, setDeposit] = useState("");
  const [advance, setAdvance] = useState("");
  const [bedrooms, setBedrooms] = useState("0");
  const [furnished, setFurnished] = useState(false);
  const [location, setLocation] = useState("");
  const [caretakerName, setCaretakerName] = useState("");
  const [caretakerPhone, setCaretakerPhone] = useState("");
  const [visibility, setVisibility] = useState<"general" | "student" | "both">(
    "general",
  );
  const [universityId, setUniversityId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  const refresh = useCallback(async () => {
    setError(null);
    try {
      const next = await fetchMyListing(id);
      setListing(next);
      setTitle(next.title);
      setDescription(next.description);
      setPropertyTypeId(next.property_type_id);
      setRent(String(next.rent_ksh));
      setDeposit(next.deposit_ksh != null ? String(next.deposit_ksh) : "");
      setAdvance(next.advance_ksh != null ? String(next.advance_ksh) : "");
      setBedrooms(String(next.bedrooms));
      setFurnished(next.is_furnished);
      setLocation(next.location_text);
      setCaretakerName(next.caretaker_name ?? "");
      setCaretakerPhone(next.caretaker_phone ?? "");
      setVisibility(next.visibility);
      setUniversityId(next.university_id ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load listing.");
    }
  }, [id]);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
    void (async () => {
      try {
        const [t, u] = await Promise.all([
          fetchPosterPropertyTypes(),
          fetchUniversities(),
        ]);
        setTypes(t);
        setUniversities(u);
      } catch {
        /* ignore secondary load errors */
      }
    })();
  }, [refresh]);

  const editable =
    listing?.status === "draft" || listing?.status === "rejected";

  async function onSave(e: FormEvent) {
    e.preventDefault();
    if (!editable) return;
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      const depositVal = deposit.trim() === "" ? null : Number(deposit);
      const advanceVal = advance.trim() === "" ? null : Number(advance);
      if (
        (depositVal != null && Number.isNaN(depositVal)) ||
        (advanceVal != null && Number.isNaN(advanceVal))
      ) {
        setError("Deposit and advance must be numbers when set.");
        setPending(false);
        return;
      }
      await updateListing(id, {
        title: title.trim(),
        description: description.trim(),
        property_type_id: propertyTypeId,
        rent_ksh: Number(rent),
        deposit_ksh: depositVal,
        advance_ksh: advanceVal,
        bedrooms: Number(bedrooms) || 0,
        is_furnished: furnished,
        location_text: location.trim(),
        caretaker_name: caretakerName.trim(),
        caretaker_phone: caretakerPhone.trim(),
        visibility,
        university_id: visibility === "general" ? null : universityId || null,
      });
      setMessage("Draft saved.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setPending(false);
    }
  }

  async function onPublicLocationChange(nextPublic: boolean) {
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await updateListing(id, {
        viewing_scheduled_at: nextPublic ? new Date().toISOString() : null,
      });
      setMessage(
        nextPublic
          ? "Public location on — seekers see the exact map pin."
          : "Private location on — seekers see an approximate pin only.",
      );
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not update location privacy.",
      );
    } finally {
      setPending(false);
    }
  }

  async function onTakeOffline() {
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await updateListing(id, { status: "archived" });
      setMessage("Listing is offline — it no longer appears in public browse.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not take listing offline.");
    } finally {
      setPending(false);
    }
  }

  async function onRestoreToBrowse() {
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await updateListing(id, { status: "published" });
      setMessage("Listing restored — it is back in public browse.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not restore listing.");
    } finally {
      setPending(false);
    }
  }

  async function onEditListing() {
    const ok = window.confirm(
      "Editing takes this listing out of browse. You must submit again for admin approval before it returns.",
    );
    if (!ok) return;
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await updateListing(id, { status: "draft" });
      setMessage(
        "Listing moved to draft. Edit below, then submit for admin review.",
      );
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not open listing for edit.",
      );
    } finally {
      setPending(false);
    }
  }

  async function onPhoto(file: File | null) {
    if (!file || !editable) return;
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await uploadListingPhoto(id, file);
      setMessage("Photo uploaded.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not upload photo.");
    } finally {
      setPending(false);
    }
  }

  async function onSubmitForReview() {
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      await submitListing(id);
      setMessage("Submitted for admin review.");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit.");
    } finally {
      setPending(false);
    }
  }

  async function onCancelEdit() {
    const ok = window.confirm(
      "Cancel edit? Your changes will be discarded and the listing restored to how it was before you started editing.",
    );
    if (!ok) return;
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      const restored = await cancelListingEdit(id);
      setMessage(
        restored.status === "archived"
          ? "Edit cancelled — listing restored offline."
          : "Edit cancelled — listing restored to browse.",
      );
      await refresh();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not cancel edit.",
      );
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 pb-12 pt-8 sm:px-6 lg:pt-10">
        <Link
          href="/dashboard/poster/listings"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          My listings
        </Link>

        <div className="mt-6 space-y-2 font-[family-name:var(--font-sans)]">
          {listing ? (
            <p className="text-sm text-[var(--muted)]">
              Status:{" "}
              {listing.moderation_hold
                ? "Under moderation review"
                : statusLabel(listing.status)}
              {listing.rejection_reason
                ? ` — ${listing.rejection_reason}`
                : null}
            </p>
          ) : (
            <p className="text-sm text-[var(--muted)]">Loading listing…</p>
          )}
          {!user?.is_verified_poster ? (
            <p className="text-sm text-[var(--muted)]">
              Verify your identity before submitting.{" "}
              <Link
                href="/dashboard/poster/verification"
                className="text-[var(--accent)] underline"
              >
                Verification
              </Link>
            </p>
          ) : null}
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

        {listing ? (
          <section className="mt-12 border-t border-[color-mix(in_srgb,var(--accent)_14%,transparent)] pt-10">
            <h2 className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]">
              Manage listing
            </h2>

            {editable && listing.moderation_hold ? (
              <p className="mt-6 max-w-3xl text-sm text-[var(--foreground)]">
                Under moderation review. Submit your edits for staff review; the
                listing returns to browse only after a moderator approves it.
              </p>
            ) : null}
            {editable ? (
              <form
                onSubmit={(e) => void onSave(e)}
                className="mt-8 flex max-w-3xl flex-col gap-4 font-[family-name:var(--font-sans)]"
              >
                <label className="flex flex-col gap-1 text-sm">
                  Title
                  <input
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                    required
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Description
                  <textarea
                    className="min-h-24 rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Property type
                  <select
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={propertyTypeId}
                    onChange={(e) => setPropertyTypeId(e.target.value)}
                  >
                    {types.map((t) => (
                      <option key={t.id} value={t.id}>
                        {propertyTypeLabel(t)}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Rent (KSh)
                  <input
                    type="number"
                    min={0}
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={rent}
                    onChange={(e) => setRent(e.target.value)}
                    required
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Deposit (KSh, optional)
                  <input
                    type="number"
                    min={0}
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={deposit}
                    onChange={(e) => setDeposit(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Advance (KSh, optional)
                  <input
                    type="number"
                    min={0}
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={advance}
                    onChange={(e) => setAdvance(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Bedrooms
                  <input
                    type="number"
                    min={0}
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={bedrooms}
                    onChange={(e) => setBedrooms(e.target.value)}
                  />
                </label>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={furnished}
                    onChange={(e) => setFurnished(e.target.checked)}
                  />
                  Furnished
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Location
                  <input
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={location}
                    onChange={(e) => setLocation(e.target.value)}
                    required
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Caretaker name (optional)
                  <input
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={caretakerName}
                    onChange={(e) => setCaretakerName(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Caretaker phone (optional)
                  <input
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={caretakerPhone}
                    onChange={(e) => setCaretakerPhone(e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1 text-sm">
                  Visibility
                  <select
                    className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                    value={visibility}
                    onChange={(e) =>
                      setVisibility(
                        e.target.value as "general" | "student" | "both",
                      )
                    }
                  >
                    <option value="general">General</option>
                    <option value="student">Student</option>
                    <option value="both">Both</option>
                  </select>
                </label>
                {visibility !== "general" ? (
                  <label className="flex flex-col gap-1 text-sm">
                    University
                    <select
                      className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
                      value={universityId}
                      onChange={(e) => setUniversityId(e.target.value)}
                      required
                    >
                      <option value="">Select university</option>
                      {universities.map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.name}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}
                <label className="flex flex-col gap-1 text-sm">
                  Add photo
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    disabled={!user?.is_verified_poster}
                    onChange={(e) => void onPhoto(e.target.files?.[0] ?? null)}
                  />
                  {!user?.is_verified_poster ? (
                    <span
                      className="text-xs text-[var(--muted)]"
                      data-testid="photos-locked"
                    >
                      Photos unlock after your account is verified. You can
                      draft the listing text now.
                    </span>
                  ) : null}
                </label>
                <div className="mt-2 flex flex-wrap gap-3">
                  <button
                    type="submit"
                    disabled={pending}
                    className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
                  >
                    {pending ? "Saving…" : "Save draft"}
                  </button>
                  <button
                    type="button"
                    disabled={pending || !user?.is_verified_poster}
                    onClick={() => void onSubmitForReview()}
                    className="rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)] disabled:opacity-60"
                  >
                    Submit for review
                  </button>
                  {listing.can_cancel_edit ? (
                    <button
                      type="button"
                      disabled={pending}
                      onClick={() => void onCancelEdit()}
                      className="rounded border border-[var(--muted)] px-4 py-2 text-[var(--muted)] disabled:opacity-60"
                    >
                      Cancel edit
                    </button>
                  ) : null}
                </div>
                {listing.can_cancel_edit ? (
                  <p className="text-xs text-[var(--muted)]">
                    Cancel edit discards changes and restores the listing to
                    browse (or offline) as it was before you started editing.
                    Submit for review commits changes for admin approval.
                  </p>
                ) : null}
              </form>
            ) : (
              <div className="mt-8 max-w-3xl font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
                {(listing.caretaker_name || listing.caretaker_phone) && (
                  <p>
                    Caretaker: {listing.caretaker_name || "—"}
                    {listing.caretaker_phone
                      ? ` · ${listing.caretaker_phone}`
                      : ""}
                  </p>
                )}
                {listing.status === "published" ? (
                  <div className="mt-6 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--background)_88%,white)] px-4 py-3">
                      <div className="min-w-0">
                        <p className="font-medium text-[var(--foreground)]">
                          {listing.viewing_scheduled_at
                            ? "Public location"
                            : "Private location"}
                        </p>
                        <p className="mt-0.5 text-xs text-[var(--muted)]">
                          Public shows the exact map pin. Private keeps an
                          approximate pin for seekers. The listing stays in browse
                          either way.
                        </p>
                      </div>
                      <label className="inline-flex cursor-pointer items-center gap-2">
                        <span className="text-xs text-[var(--muted)]">Private</span>
                        <input
                          type="checkbox"
                          role="switch"
                          aria-label="Public location"
                          className="peer sr-only"
                          checked={Boolean(listing.viewing_scheduled_at)}
                          disabled={pending}
                          onChange={(e) =>
                            void onPublicLocationChange(e.target.checked)
                          }
                        />
                        <span
                          aria-hidden
                          className="relative h-6 w-11 rounded-full bg-[var(--muted)]/35 transition peer-checked:bg-[var(--accent)] peer-focus-visible:outline peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-[var(--accent)] peer-disabled:opacity-60 after:absolute after:left-0.5 after:top-0.5 after:h-5 after:w-5 after:rounded-full after:bg-white after:transition peer-checked:after:translate-x-5"
                        />
                        <span className="text-xs text-[var(--muted)]">Public</span>
                      </label>
                    </div>
                    <div className="flex flex-wrap gap-3">
                      <button
                        type="button"
                        disabled={pending}
                        onClick={() => void onEditListing()}
                        className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
                      >
                        Edit listing
                      </button>
                      <button
                        type="button"
                        disabled={pending}
                        onClick={() => void onTakeOffline()}
                        className="rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)] disabled:opacity-60"
                      >
                        Take offline
                      </button>
                    </div>
                    <p className="text-xs text-[var(--muted)]">
                      Edit withdraws to draft for changes and re-review. Offline
                      removes this listing from general and student browse; you can
                      restore it later without another admin review.
                    </p>
                  </div>
                ) : listing.moderation_hold ? (
                  <div className="mt-6 space-y-3">
                    <p className="text-[var(--foreground)]">
                      Under moderation review. This listing is not in public
                      browse and cannot be published or restored until staff
                      complete their review.
                    </p>
                    <div className="flex flex-wrap gap-3">
                      <button
                        type="button"
                        disabled={pending}
                        onClick={() => void onEditListing()}
                        className="rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)] disabled:opacity-60"
                      >
                        Edit listing
                      </button>
                    </div>
                  </div>
                ) : listing.status === "archived" ? (
                  <div className="mt-6 space-y-3">
                    <p className="text-[var(--foreground)]">
                      This listing is offline and does not appear in public browse.
                    </p>
                    <div className="flex flex-wrap gap-3">
                      <button
                        type="button"
                        disabled={pending}
                        onClick={() => void onEditListing()}
                        className="rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)] disabled:opacity-60"
                      >
                        Edit listing
                      </button>
                      <button
                        type="button"
                        disabled={pending}
                        onClick={() => void onRestoreToBrowse()}
                        className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
                      >
                        Restore to browse
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="mt-4">
                    This listing is not editable while status is{" "}
                    {statusLabel(listing.status)}.
                  </p>
                )}
              </div>
            )}
          </section>
        ) : null}
      </main>
    </div>
  );
}

export default function ListingDetailPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <ListingDetailBody />
    </RequireAuth>
  );
}
