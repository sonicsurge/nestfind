"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { getStoredUser, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import { useUtilityOptions } from "@/lib/content-hooks";
import {
  createListing,
  fetchPosterPropertyTypes,
  propertyTypeLabel,
  fetchUniversities,
  uploadListingPhoto,
  type PropertyType,
  type University,
} from "@/lib/listings";

function NewListingBody() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [types, setTypes] = useState<PropertyType[]>([]);
  const [universities, setUniversities] = useState<University[]>([]);
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [propertyTypeId, setPropertyTypeId] = useState("");
  const [customType, setCustomType] = useState("");
  const [rent, setRent] = useState("");
  const [deposit, setDeposit] = useState("");
  const [advance, setAdvance] = useState("");
  const [bedrooms, setBedrooms] = useState("0");
  const [furnished, setFurnished] = useState(false);
  const [utilityChecks, setUtilityChecks] = useState<Record<string, boolean>>({
    water: true,
  });
  const utilityOptions = useUtilityOptions();
  const [location, setLocation] = useState("");
  const [caretakerName, setCaretakerName] = useState("");
  const [caretakerPhone, setCaretakerPhone] = useState("");
  const [visibility, setVisibility] = useState<"general" | "student" | "both">(
    "general",
  );
  const [universityId, setUniversityId] = useState("");
  const [photo, setPhoto] = useState<File | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    setUser(getStoredUser());
    void (async () => {
      try {
        const [t, u] = await Promise.all([
          fetchPosterPropertyTypes(),
          fetchUniversities(),
        ]);
        setTypes(t);
        setUniversities(u);
        if (t[0]) setPropertyTypeId(t[0].id);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load form data.");
      }
    })();
  }, []);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    const rentKsh = Number(rent);
    if (!title.trim() || !location.trim() || Number.isNaN(rentKsh)) {
      setError("Title, location, and rent are required.");
      return;
    }
    if (!customType.trim() && !propertyTypeId) {
      setError("Choose a property type or enter a custom type.");
      return;
    }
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
      const listing = await createListing({
        title: title.trim(),
        description: description.trim(),
        property_type_id: customType.trim() ? null : propertyTypeId,
        custom_property_type_name: customType.trim() || undefined,
        rent_ksh: rentKsh,
        deposit_ksh: depositVal,
        advance_ksh: advanceVal,
        bedrooms: Number(bedrooms) || 0,
        is_furnished: furnished,
        utilities: Object.fromEntries(
          utilityOptions.map((item) => [item.key, utilityChecks[item.key] === true]),
        ),
        location_text: location.trim(),
        caretaker_name: caretakerName.trim(),
        caretaker_phone: caretakerPhone.trim(),
        visibility,
        university_id:
          visibility === "general" ? null : universityId || null,
      });
      if (photo && user?.is_verified_poster) {
        await uploadListingPhoto(listing.id, photo);
      }
      router.push(`/dashboard/poster/listings/${listing.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create listing.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-12 pt-8 sm:px-6">
        <Link
          href="/dashboard/poster/listings"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          My listings
        </Link>
        <h1 className="mt-8 font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">
          New listing
        </h1>
        <p className="mt-3 max-w-xl font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Save as draft, add a photo, then submit once you are a Verified Poster.
          {!user?.is_verified_poster
            ? " You still need verification before submit."
            : null}
        </p>
        <form
          onSubmit={(e) => void onSubmit(e)}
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
            disabled={Boolean(customType.trim())}
          >
            {types.map((t) => (
              <option key={t.id} value={t.id}>
                {propertyTypeLabel(t)}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Or custom type name
          <input
            className="rounded border border-[var(--muted)]/40 bg-transparent px-3 py-2"
            value={customType}
            onChange={(e) => setCustomType(e.target.value)}
            placeholder="e.g. Servant quarter"
          />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Rent (KSh / month)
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
        <div className="flex flex-wrap gap-4 text-sm">
          {utilityOptions.map((item) => (
            <label key={item.key} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={utilityChecks[item.key] === true}
                onChange={(event) =>
                  setUtilityChecks((current) => ({
                    ...current,
                    [item.key]: event.target.checked,
                  }))
                }
              />
              {item.label}
            </label>
          ))}
        </div>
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
          Cover photo (optional)
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            disabled={!user?.is_verified_poster}
            onChange={(e) => setPhoto(e.target.files?.[0] ?? null)}
          />
          {!user?.is_verified_poster ? (
            <span className="text-xs text-[var(--muted)]" data-testid="photos-locked">
              Photos unlock after your account is verified. You can draft the
              listing text now.
            </span>
          ) : null}
        </label>
        {error ? <p className="text-sm text-red-700">{error}</p> : null}
        <button
          type="submit"
          disabled={pending}
          className="mt-2 rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
        >
          {pending ? "Saving…" : "Save draft"}
        </button>
        </form>
      </main>
    </div>
  );
}

export default function NewListingPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <NewListingBody />
    </RequireAuth>
  );
}
