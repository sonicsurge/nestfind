"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import {
  approveVerification,
  fetchVerificationFileBlob,
  getAdminVerification,
  rejectVerification,
  type AdminVerificationApplication,
  type VerificationAttestation,
  type VerificationVaultField,
} from "@/lib/verification";
import { RequireAuth } from "@/lib/require-auth";
import { formatMoment } from "@/lib/dates";

const DOC_FIELDS: {
  field: VerificationVaultField;
  label: string;
  required: boolean;
}[] = [
  { field: "id_front", label: "ID front", required: true },
  { field: "id_back", label: "ID back", required: true },
  { field: "selfie", label: "Selfie", required: true },
  { field: "approval_letter", label: "Approval letter", required: false },
];

const EMPTY_ATTESTATION: VerificationAttestation = {
  id_front_reviewed: false,
  id_back_reviewed: false,
  submitted_photo_compared: false,
  identity_consistent: false,
};

const ATTESTATION_LABELS: Record<keyof VerificationAttestation, string> = {
  id_front_reviewed: "I reviewed the ID front.",
  id_back_reviewed: "I reviewed the ID back.",
  submitted_photo_compared: "I compared the submitted face photo with the ID.",
  identity_consistent: "The materials are consistent enough for the limited identity-review claim.",
};

function VaultDocPreview({
  applicationId,
  field,
  label,
  present,
}: {
  applicationId: string;
  field: VerificationVaultField;
  label: string;
  present: boolean;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isImage, setIsImage] = useState(true);

  useEffect(() => {
    if (!present) return;
    let objectUrl: string | null = null;
    let cancelled = false;
    void (async () => {
      try {
        const blob = await fetchVerificationFileBlob(applicationId, field);
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setIsImage(blob.type.startsWith("image/"));
        setUrl(objectUrl);
      } catch {
        if (!cancelled) setError("Could not load document.");
      }
    })();
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [applicationId, field, present]);

  if (!present) {
    return (
      <div className="rounded-xl border border-dashed border-[var(--muted)]/30 px-4 py-8 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        {label}: not submitted
      </div>
    );
  }

  return (
    <figure className="overflow-hidden rounded-xl border border-[color-mix(in_srgb,var(--accent)_16%,transparent)] bg-[color-mix(in_srgb,var(--background)_70%,white)]">
      <figcaption className="border-b border-[color-mix(in_srgb,var(--accent)_12%,transparent)] px-3 py-2 font-[family-name:var(--font-sans)] text-sm font-medium text-[var(--foreground)]">
        {label}
      </figcaption>
      {error ? (
        <p className="px-3 py-6 text-sm text-red-700">{error}</p>
      ) : !url ? (
        <p className="px-3 py-6 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Loading…
        </p>
      ) : isImage ? (
        // eslint-disable-next-line @next/next/no-img-element -- blob URLs from vault stream
        <img src={url} alt={label} className="max-h-80 w-full object-contain bg-white/60" />
      ) : (
        <div className="px-3 py-6 font-[family-name:var(--font-sans)] text-sm">
          <a
            href={url}
            download
            className="text-[var(--accent)] underline"
          >
            Download {label}
          </a>
        </div>
      )}
    </figure>
  );
}

function fieldPresent(
  app: AdminVerificationApplication,
  field: VerificationVaultField,
): boolean {
  switch (field) {
    case "id_front":
      return app.has_id_front;
    case "id_back":
      return app.has_id_back;
    case "selfie":
      return app.has_selfie;
    case "approval_letter":
      return app.has_approval_letter;
    default:
      return false;
  }
}

function AdminVerificationDetailBody() {
  const router = useRouter();
  const params = useParams();
  const id = typeof params.id === "string" ? params.id : "";

  const [app, setApp] = useState<AdminVerificationApplication | null>(null);
  const [rejectNotes, setRejectNotes] = useState("");
  const [attestation, setAttestation] =
    useState<VerificationAttestation>(EMPTY_ATTESTATION);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    if (!id) return;
    setError(null);
    try {
      setApp(await getAdminVerification(id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load application.");
      setApp(null);
    }
  }, [id]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function onApprove() {
    if (!id) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await approveVerification(id, attestation);
      setMessage(
        updated.has_approval_letter
          ? "Approved — verified poster and student-verified."
          : "Approved — verified poster.",
      );
      router.push("/dashboard/admin/verification");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed.");
    } finally {
      setBusy(false);
    }
  }

  const canApprove = Object.values(attestation).every(Boolean);

  async function onReject() {
    if (!id) return;
    const notes = rejectNotes.trim();
    if (notes.length < 3) {
      setError("Rejection reason must be at least 3 characters.");
      return;
    }
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await rejectVerification(id, notes);
      setMessage("Application rejected.");
      router.push("/dashboard/admin/verification");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 pb-12 pt-8 sm:px-6">
        <Link
          href="/dashboard/admin/verification"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          Pending applications
        </Link>

        <div className="mt-6 space-y-2 font-[family-name:var(--font-sans)]">
          {app ? (
            <>
              <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">
                {app.poster_email}
              </h1>
              <p className="text-sm text-[var(--muted)]">
                Status: {app.status}
                {app.has_approval_letter ? " · Includes approval letter" : ""}
                {" · "}
                Submitted {formatMoment(app.created_at)}
              </p>
            </>
          ) : (
            <p className="text-sm text-[var(--muted)]">Loading application…</p>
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

        {app ? (
          <div className="mt-8 grid gap-4 sm:grid-cols-2">
            {DOC_FIELDS.map((doc) => (
              <VaultDocPreview
                key={doc.field}
                applicationId={app.id}
                field={doc.field}
                label={doc.label}
                present={fieldPresent(app, doc.field)}
              />
            ))}
          </div>
        ) : null}

        {app && app.status === "pending" ? (
          <section className="mt-12 border-t border-[color-mix(in_srgb,var(--accent)_14%,transparent)] pt-10">
            <h2 className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]">
              Review
            </h2>
            <p className="mt-2 max-w-2xl font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              Approve without a letter sets Verified Poster only. Approve with an
              approval letter also sets student-verified. This is a manual
              ID-and-submitted-photo comparison, not proof of liveness.
            </p>
            <fieldset className="mt-6 max-w-3xl space-y-3 font-[family-name:var(--font-sans)] text-sm">
              <legend className="font-medium text-[var(--foreground)]">Required reviewer attestation</legend>
              {(Object.keys(ATTESTATION_LABELS) as (keyof VerificationAttestation)[]).map((key) => (
                <label key={key} className="flex items-start gap-2 text-[var(--muted)]">
                  <input
                    type="checkbox"
                    checked={attestation[key]}
                    disabled={busy}
                    onChange={(event) => setAttestation((current) => ({
                      ...current,
                      [key]: event.target.checked,
                    }))}
                  />
                  <span>{ATTESTATION_LABELS[key]}</span>
                </label>
              ))}
            </fieldset>
            <div className="mt-6 flex max-w-3xl flex-wrap items-end gap-3 font-[family-name:var(--font-sans)] text-sm">
              <button
                type="button"
                disabled={busy || !canApprove}
                onClick={() => void onApprove()}
                className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
              >
                Approve
              </button>
              <label className="flex min-w-[14rem] flex-1 flex-col gap-1">
                <span className="text-xs text-[var(--muted)]">Reject reason</span>
                <input
                  className="rounded border border-[var(--muted)]/30 bg-transparent px-3 py-2"
                  value={rejectNotes}
                  onChange={(e) => setRejectNotes(e.target.value)}
                  placeholder="Why reject?"
                  disabled={busy}
                />
              </label>
              <button
                type="button"
                disabled={busy}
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

export default function AdminVerificationDetailPage() {
  return (
    <RequireAuth allowedRoles={["admin"]}>
      <AdminVerificationDetailBody />
    </RequireAuth>
  );
}
