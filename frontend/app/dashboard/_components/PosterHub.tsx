"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  DashboardHubShell,
  type DashboardHubMode,
} from "@/app/dashboard/_components/DashboardHubShell";
import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";

type Props = {
  mode?: DashboardHubMode;
};

function PosterHubBody({ mode = "page" }: Props) {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);

  useEffect(() => {
    setUser(getStoredUser());
  }, []);

  async function onLogout() {
    await logout();
    router.push("/login");
  }

  return (
    <DashboardHubShell
      title="Poster dashboard"
      description={
        <div className="space-y-1.5">
          <p>
            <span className="font-medium text-[var(--foreground)]">
              Verified Poster
            </span>
            {" — "}
            Nestfind checks your national ID. Only then can you submit a
            listing for review.
          </p>
          <p>
            <span className="font-medium text-[var(--foreground)]">Draft</span>
            {" — "}
            save and edit privately.{" "}
            <span className="font-medium text-[var(--foreground)]">
              Submit for review
            </span>
            {" — "}
            admin must approve every listing before it goes public, even if you
            are already verified.
          </p>
          <p>
            <span className="font-medium text-[var(--foreground)]">
              Student Verified
            </span>
            {" — "}
            Verified Poster plus a university approval letter, so listings can
            appear in student housing search. Optional unless you want that
            audience.
          </p>
        </div>
      }
      mode={mode}
      headerAction={
        <button
          type="button"
          onClick={() => void onLogout()}
          className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
        >
          Log out
        </button>
      }
    >
      {user ? (
        <p className="font-[family-name:var(--font-sans)] text-sm">
          Signed in as <strong>{user.email}</strong>
        </p>
      ) : null}
      <div className="mt-3 flex flex-wrap gap-2 font-[family-name:var(--font-sans)] text-sm">
        {user?.is_verified_poster ? (
          <span className="rounded border border-[var(--accent)] px-2 py-1 text-[var(--accent)]">
            Verified Poster
          </span>
        ) : (
          <span className="rounded border border-[var(--muted)]/40 px-2 py-1 text-[var(--muted)]">
            Not verified
          </span>
        )}
        {user?.is_student_verified ? (
          <span className="rounded border border-[var(--accent)] px-2 py-1 text-[var(--accent)]">
            Student Verified
          </span>
        ) : null}
      </div>
      <div className="mt-4 flex flex-wrap gap-3">
        <Link
          href="/dashboard/poster/verification"
          className="inline-flex w-fit rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white"
        >
          {user?.is_verified_poster ? "Verification status" : "Start verification"}
        </Link>
        <Link
          href="/dashboard/poster/listings"
          className="inline-flex w-fit rounded border border-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-[var(--accent)]"
        >
          My listings
        </Link>
      </div>
    </DashboardHubShell>
  );
}

export function PosterHub({ mode = "page" }: Props) {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <PosterHubBody mode={mode} />
    </RequireAuth>
  );
}
