"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";

import { AuthModalShell } from "@/app/(auth)/_components/AuthModalShell";
import { ListingPublicView } from "@/app/(public)/listings/[id]/ListingPublicView";
import {
  fetchPublicListing,
  reportListing,
  type ReportReason,
} from "@/lib/browse";
import {
  AUTH_CHANGE_EVENT,
  fetchMe,
  getAccessToken,
  getStoredUser,
  logout,
  type AuthUser,
  type Role,
} from "@/lib/auth";
import {
  listingAuthChangeAction,
  listingProjectionForSession,
  protectedRestoreAction,
} from "@/lib/protected-history-policy.mjs";
import type { Listing } from "@/lib/listings";
import { fetchListingContact, type ListingContact } from "@/lib/listings";

function browseBackHref(from: string | null): string {
  if (from === "student") return "/browse/student";
  if (from === "general") return "/browse/general";
  return "/browse/general";
}

function listingNextPath(id: string, from: string | null): string {
  const base = `/listings/${id}`;
  if (from === "student" || from === "general") {
    return `${base}?from=${from}`;
  }
  return base;
}

function ListingDetailPage() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();
  const [listing, setListing] = useState<Listing | null>(null);
  const [contact, setContact] = useState<ListingContact | null>(null);
  const [error, setError] = useState("");
  const [showReport, setShowReport] = useState(false);
  const [reportReason, setReportReason] =
    useState<ReportReason>("pay_before_viewing");
  const [reportDetails, setReportDetails] = useState("");
  const [reportMsg, setReportMsg] = useState("");
  const [reportError, setReportError] = useState("");
  const [reportBusy, setReportBusy] = useState(false);
  const [seekerGateUser, setSeekerGateUser] = useState<AuthUser | null>(null);

  const fromParam = searchParams.get("from");
  const backHref = browseBackHref(fromParam);
  const nextPath = listingNextPath(params.id, fromParam);

  useEffect(() => {
    let seq = 0;
    let cancelled = false;
    let sessionConfirmed = false;

    function concealPrivileged() {
      seq += 1;
      sessionConfirmed = false;
      setContact(null);
      setSeekerGateUser(null);
      setListing((current) => listingProjectionForSession(current, false));
    }

    async function loadListing() {
      const current = ++seq;
      try {
        const data = await fetchPublicListing(params.id);
        let confirmed = false;
        try {
          await fetchMe();
          confirmed = true;
        } catch {
          confirmed = false;
        }
        if (cancelled || current !== seq) return;
        sessionConfirmed = confirmed;
        setListing(listingProjectionForSession(data, confirmed));
        setError("");
        if (!confirmed) {
          setContact(null);
          return;
        }
        try {
          const disclosure = await fetchListingContact(params.id);
          if (!cancelled && current === seq) setContact(disclosure);
        } catch {
          // Contact is an optional restricted projection; keep public browse usable.
          if (!cancelled && current === seq) setContact(null);
        }
      } catch (err) {
        if (cancelled || current !== seq) return;
        setError(err instanceof Error ? err.message : "Could not load listing.");
      }
    }

    function onPageShow(event: PageTransitionEvent) {
      const action = protectedRestoreAction({ type: "pageshow", persisted: event.persisted });
      if (!action.conceal) return;
      concealPrivileged();
      void loadListing();
    }
    function onPopState() {
      if (!protectedRestoreAction({ type: "popstate" }).conceal) return;
      concealPrivileged();
      void loadListing();
    }
    function onAuthChange() {
      const action = listingAuthChangeAction({
        storedUserPresent: Boolean(getStoredUser()),
        sessionConfirmed,
      });
      if (!action.conceal && !action.reload) return;
      if (action.conceal) concealPrivileged();
      if (action.reload) void loadListing();
    }

    void loadListing();
    window.addEventListener("pageshow", onPageShow);
    window.addEventListener("popstate", onPopState);
    window.addEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    return () => {
      cancelled = true;
      window.removeEventListener("pageshow", onPageShow);
      window.removeEventListener("popstate", onPopState);
      window.removeEventListener(AUTH_CHANGE_EVENT, onAuthChange);
    };
  }, [params.id]);

  function onRequestScout() {
    if (!getAccessToken()) {
      router.push(`/login?next=${encodeURIComponent(nextPath)}`);
      return;
    }
    const user = getStoredUser();
    const role: Role | undefined = user?.role;
    if (role === "seeker" || role === "student") {
      router.push(`/dashboard/${role}/briefs/new?listing=${params.id}`);
      return;
    }
    if (user) {
      setSeekerGateUser(user);
      return;
    }
    router.push(`/login?next=${encodeURIComponent(nextPath)}`);
  }

  async function onLogoutForSeekerSignup() {
    await logout({ redirect: false });
    setSeekerGateUser(null);
    router.push(
      `/register?role=seeker&next=${encodeURIComponent(nextPath)}`,
    );
  }

  function openReport() {
    if (!getAccessToken()) {
      router.push(`/login?next=${encodeURIComponent(nextPath)}`);
      return;
    }
    setShowReport(true);
  }

  async function onReport(event: FormEvent) {
    event.preventDefault();
    if (!getAccessToken()) {
      router.push(`/login?next=${encodeURIComponent(nextPath)}`);
      return;
    }
    setReportBusy(true);
    setReportError("");
    setReportMsg("");
    try {
      await reportListing(params.id, {
        reason: reportReason,
        details: reportDetails,
      });
      setReportMsg("Thanks — we received your report.");
      setShowReport(false);
      setReportDetails("");
    } catch (err) {
      setReportError(err instanceof Error ? err.message : "Report failed.");
    } finally {
      setReportBusy(false);
    }
  }

  if (error) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)]">
        <p className="text-red-700">{error}</p>
        <Link
          href={backHref}
          className="mt-4 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
        >
          Back to browse
        </Link>
      </main>
    );
  }

  if (!listing) {
    return (
      <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Loading listing…
      </main>
    );
  }

  return (
    <main>
      <ListingPublicView
        listing={listing}
        variant="public"
        contact={contact}
        reportMsg={reportMsg}
        onRequestScout={onRequestScout}
        onReportClick={openReport}
        backLink={
          <Link
            href={backHref}
            className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
          >
            ← Back to browse
          </Link>
        }
      />

      {seekerGateUser ? (
        <AuthModalShell
          title="Seeker account required"
          description="Requesting a scout needs a Seeker account. Log out of your current session, then register as a Seeker. Student signup remains available on the register form for campus hunters."
          closeTo={nextPath}
          mode="overlay"
          onClose={() => setSeekerGateUser(null)}
        >
          <p className="font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            You are signed in as <strong>{seekerGateUser.email}</strong> (
            {seekerGateUser.role}).
          </p>
          <button
            type="button"
            onClick={() => void onLogoutForSeekerSignup()}
            className="mt-6 w-full rounded-xl bg-[var(--accent)] px-4 py-2.5 font-[family-name:var(--font-sans)] text-white"
          >
            Log out to sign up as Seeker
          </button>
          <p className="mt-4 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
            <button
              type="button"
              onClick={() => setSeekerGateUser(null)}
              className="text-[var(--accent)] underline"
            >
              Stay on this listing
            </button>
          </p>
        </AuthModalShell>
      ) : null}

      {showReport ? (
        <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center">
          <form
            onSubmit={onReport}
            className="w-full max-w-md rounded bg-[var(--background)] p-6 shadow-lg"
          >
            <h3 className="font-[family-name:var(--font-display)] text-xl">
              Report this listing
            </h3>
            <label className="mt-4 flex flex-col gap-1 text-sm">
              <span className="text-[var(--muted)]">Reason</span>
              <select
                value={reportReason}
                onChange={(e) => setReportReason(e.target.value as ReportReason)}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
              >
                <option value="pay_before_viewing">Pay before viewing</option>
                <option value="fake_listing">Fake listing</option>
                <option value="other">Other</option>
              </select>
            </label>
            <label className="mt-3 flex flex-col gap-1 text-sm">
              <span className="text-[var(--muted)]">Details (optional)</span>
              <textarea
                value={reportDetails}
                onChange={(e) => setReportDetails(e.target.value)}
                rows={3}
                className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
              />
            </label>
            {reportError ? (
              <p className="mt-2 text-sm text-red-700">{reportError}</p>
            ) : null}
            <div className="mt-5 flex justify-end gap-3 text-sm">
              <button
                type="button"
                onClick={() => setShowReport(false)}
                className="px-3 py-2 text-[var(--muted)]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={reportBusy}
                className="rounded bg-[var(--accent)] px-4 py-2 text-white disabled:opacity-60"
              >
                {reportBusy ? "Sending…" : "Submit report"}
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </main>
  );
}

export default function ListingDetailPageRoute() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto max-w-3xl px-4 py-16 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading listing…
        </main>
      }
    >
      <ListingDetailPage />
    </Suspense>
  );
}
