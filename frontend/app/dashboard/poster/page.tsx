"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { getStoredUser, logout, type AuthUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";

function PosterDashboardBody() {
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
    <main className="mx-auto flex min-h-screen w-full max-w-lg flex-col px-6 py-12">
      <div className="flex items-center justify-between gap-4">
        <Link
          href="/"
          className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]"
        >
          Nestfind
        </Link>
        <button
          type="button"
          onClick={() => void onLogout()}
          className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] underline"
        >
          Log out
        </button>
      </div>
      <h1 className="mt-10 font-[family-name:var(--font-display)] text-3xl">
        Poster dashboard
      </h1>
      <p className="mt-3 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Verify your identity, then create listing drafts and submit them for
        admin approval.
      </p>
      {user ? (
        <p className="mt-6 font-[family-name:var(--font-sans)] text-sm">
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
    </main>
  );
}

export default function PosterDashboardPage() {
  return (
    <RequireAuth allowedRoles={["poster"]}>
      <PosterDashboardBody />
    </RequireAuth>
  );
}
