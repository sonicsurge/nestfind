"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useState } from "react";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import {
  fetchMe,
  getStoredUser,
  storeAuth,
  type AuthUser,
} from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import {
  applyVerification,
  fetchVerificationStatus,
  type VerificationStatusPayload,
} from "@/lib/verification";

function statusLabel(status: VerificationStatusPayload["status"]): string {
  switch (status) {
    case "pending":
      return "Pending review";
    case "approved":
      return "Approved";
    case "rejected":
      return "Rejected";
    default:
      return "Not submitted";
  }
}

function VerificationBody() {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [status, setStatus] = useState<VerificationStatusPayload | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [idFront, setIdFront] = useState<File | null>(null);
  const [idBack, setIdBack] = useState<File | null>(null);
  const [selfie, setSelfie] = useState<File | null>(null);
  const [approvalLetter, setApprovalLetter] = useState<File | null>(null);

  const refresh = useCallback(async () => {
    setLoadError(null);
    try {
      const next = await fetchVerificationStatus();
      setStatus(next);
      const me = await fetchMe();
      setUser(me);
      storeAuth({ user: me });
    } catch (err) {
      setLoadError(
        err instanceof Error ? err.message : "Could not load status.",
      );
    }
  }, []);

  useEffect(() => {
    setUser(getStoredUser());
    void refresh();
  }, [refresh]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitError(null);
    if (!idFront || !idBack || !selfie) {
      setSubmitError("ID front, ID back, and selfie are required.");
      return;
    }
    const letterUpgrade =
      Boolean(status?.is_verified_poster) && !status?.is_student_verified;
    if (letterUpgrade && !approvalLetter) {
      setSubmitError("Upload a university approval letter for Student Verified.");
      return;
    }
    setPending(true);
    try {
      await applyVerification({
        idFront,
        idBack,
        selfie,
        approvalLetter,
      });
      setIdFront(null);
      setIdBack(null);
      setSelfie(null);
      setApprovalLetter(null);
      await refresh();
    } catch (err) {
      setSubmitError(
        err instanceof Error ? err.message : "Could not submit verification.",
      );
    } finally {
      setPending(false);
    }
  }

  const showForm = !status || status.can_reapply;

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto w-full max-w-3xl flex-1 px-4 pb-12 pt-8 sm:px-6">
        <Link
          href="/dashboard/poster"
          className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
        >
          Poster dashboard
        </Link>

        <h1 className="mt-8 font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)]">
          Poster verification
        </h1>
        <p className="mt-3 max-w-xl font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Upload national ID (front and back) and a clear photo of your face for
          manual comparison. This is not a live-capture or liveness check.
          Optionally add a university approval letter for Student Verified.
        </p>

      <div className="mt-8 flex flex-wrap gap-2 font-[family-name:var(--font-sans)] text-sm">
        {user?.is_verified_poster || status?.is_verified_poster ? (
          <span className="rounded border border-[var(--accent)] px-2 py-1 text-[var(--accent)]">
            Verified Poster
          </span>
        ) : null}
        {user?.is_student_verified || status?.is_student_verified ? (
          <span className="rounded border border-[var(--accent)] px-2 py-1 text-[var(--accent)]">
            Student Verified
          </span>
        ) : null}
        {!status?.is_verified_poster && !user?.is_verified_poster ? (
          <span className="rounded border border-[var(--muted)]/40 px-2 py-1 text-[var(--muted)]">
            Not verified
          </span>
        ) : null}
      </div>

      {loadError ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-red-700" role="alert">
          {loadError}
        </p>
      ) : null}

      {status ? (
        <section className="mt-8 font-[family-name:var(--font-sans)]">
          <h2 className="text-lg font-[family-name:var(--font-display)]">Status</h2>
          <p className="mt-2 text-[var(--muted)]">
            {statusLabel(status.status)}
            {status.has_approval_letter ? " · Letter on file" : null}
          </p>
          {status.status === "rejected" && status.notes ? (
            <p className="mt-2 text-sm text-red-800">Review notes: {status.notes}</p>
          ) : null}
        </section>
      ) : null}

      {showForm ? (
        <form onSubmit={onSubmit} className="mt-8 flex flex-col gap-4">
          <h2 className="font-[family-name:var(--font-display)] text-lg">
            {status?.status === "rejected"
              ? "Re-submit documents"
              : status?.is_verified_poster && !status.is_student_verified
                ? "Add approval letter"
                : "Upload documents"}
          </h2>
          <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
            ID front
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp,application/pdf"
              required
              onChange={(e) => setIdFront(e.target.files?.[0] ?? null)}
              className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
            />
          </label>
          <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
            ID back
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp,application/pdf"
              required
              onChange={(e) => setIdBack(e.target.files?.[0] ?? null)}
              className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
            />
          </label>
          <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
            Photo of your face for manual comparison
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp"
              required
              onChange={(e) => setSelfie(e.target.files?.[0] ?? null)}
              className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
            />
          </label>
          <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
            University approval letter (optional)
            <input
              type="file"
              accept="image/jpeg,image/png,image/webp,application/pdf"
              onChange={(e) => setApprovalLetter(e.target.files?.[0] ?? null)}
              className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
            />
          </label>
          {submitError ? (
            <p className="font-[family-name:var(--font-sans)] text-sm text-red-700" role="alert">
              {submitError}
            </p>
          ) : null}
          <button
            type="submit"
            disabled={pending}
            className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
          >
            {pending ? "Submitting…" : "Submit for review"}
          </button>
        </form>
      ) : (
        <p className="mt-8 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          {status?.status === "pending" ? (
            "Your documents are in the admin queue. You will get an email when reviewed."
          ) : (
            <>
              You are verified.{" "}
              <Link
                href="/dashboard/poster/listings/new"
                className="text-[var(--accent)] underline"
              >
                Add a listing
              </Link>{" "}
              and submit it for review.
            </>
          )}
        </p>
      )}
      </main>
    </div>
  );
}

export default function PosterVerificationPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <VerificationBody />
    </RequireAuth>
  );
}
