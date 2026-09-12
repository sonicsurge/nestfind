"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams } from "next/navigation";

import { getStoredUser, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  fetchMyListing,
  fetchPropertyTypes,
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
  const [bedrooms, setBedrooms] = useState("0");
  const [furnished, setFurnished] = useState(false);
  const [location, setLocation] = useState("");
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
      setBedrooms(String(next.bedrooms));
      setFurnished(next.is_furnished);
      setLocation(next.location_text);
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
          fetchPropertyTypes(),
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
      await updateListing(id, {
        title: title.trim(),
        description: description.trim(),
        property_type_id: propertyTypeId,
        rent_ksh: Number(rent),
        bedrooms: Number(bedrooms) || 0,
        is_furnished: furnished,
        location_text: location.trim(),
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

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-lg flex-col px-6 py-12">
      <div className="flex items-center justify-between gap-4">
        <Link
          href="/"
          className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]"
        >
          Nestfind
        </Link>
        <Link
          href="/dashboard/poster/listings"
          className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
        >
          My listings
        </Link>
      </div>
      <h1 className="mt-10 font-[family-name:var(--font-display)] text-3xl">
        {listing?.title ?? "Listing"}
      </h1>
      {listing ? (
        <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Status: {statusLabel(listing.status)}
          {listing.rejection_reason
            ? ` — ${listing.rejection_reason}`
            : null}
        </p>
      ) : null}
      {!user?.is_verified_poster ? (
        <p className="mt-4 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Verify your identity before submitting.{" "}
          <Link
            href="/dashboard/poster/verification"
            className="text-[var(--accent)] underline"
          >
            Verification
          </Link>
        </p>
      ) : null}
      {listing?.photos?.length ? (
        <div className="mt-6 flex flex-wrap gap-2">
          {listing.photos.map((p) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              key={p.id}
              src={p.url}
              alt=""
              className="h-24 w-24 object-cover"
            />
          ))}
        </div>
      ) : null}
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
      {listing && editable ? (
        <form
          onSubmit={(e) => void onSave(e)}
          className="mt-8 flex flex-col gap-4 font-[family-name:var(--font-sans)]"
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
                  {t.name}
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
            Visibility
            <select
              className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
              value={visibility}
              onChange={(e) =>
                setVisibility(e.target.value as "general" | "student" | "both")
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
              onChange={(e) => void onPhoto(e.target.files?.[0] ?? null)}
            />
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
          </div>
        </form>
      ) : null}
      {listing && !editable ? (
        <div className="mt-8 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <p>KSh {listing.rent_ksh.toLocaleString()} · {listing.location_text}</p>
          <p className="mt-2 whitespace-pre-wrap">{listing.description}</p>
        </div>
      ) : null}
    </main>
  );
}

export default function ListingDetailPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <ListingDetailBody />
    </RequireAuth>
  );
}
