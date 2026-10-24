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
      description="Verify your identity, then create listing drafts and submit them for admin approval."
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
      <div className="mt-4 flex flex-wrap gap-2 font-[family-name:var(--font-sans)] text-sm">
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
      <div className="mt-8 flex flex-wrap gap-3">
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
