"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import {
  AuthModalShell,
  type AuthModalMode,
  safeNextPath,
  withNextQuery,
} from "@/app/(auth)/_components/AuthModalShell";
import {
  getAccessToken,
  getStoredUser,
  login,
  resolveAuthNextPath,
  storeAuth,
} from "@/lib/auth";

type Props = {
  mode?: AuthModalMode;
};

export function LoginForm({ mode = "page" }: Props) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const closeTo = nextPath ?? "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  // ADR-018 (B-3): one-time sign-in link token from the email. It only skips the
  // back-off; the password is still required. Strip it from the address bar at once.
  const [oneTimeToken] = useState<string | undefined>(
    () => searchParams.get("one_time")?.slice(0, 128) || undefined,
  );

  useEffect(() => {
    if (!oneTimeToken) return;
    const url = new URL(window.location.href);
    url.searchParams.delete("one_time");
    window.history.replaceState(window.history.state, "", url.pathname + url.search + url.hash);
  }, [oneTimeToken]);

  useEffect(() => {
    if (!getAccessToken()) return;
    const user = getStoredUser();
    if (!user) return;
    // Non-posters must not be sent into the poster hub via next= (white-page loop).
    const wantsPoster =
      nextPath === "/dashboard/poster" ||
      (nextPath?.startsWith("/dashboard/poster/") ?? false);
    const dest =
      wantsPoster && user.role !== "poster"
        ? `/register?role=poster&next=${encodeURIComponent(nextPath ?? "/dashboard/poster")}`
        : resolveAuthNextPath(user.role, nextPath);
    router.replace(dest);
  }, [nextPath, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      const payload = await login(email, password, oneTimeToken);
      storeAuth(payload);
      // replace so hub Close / back does not return to /login (which would re-open the hub)
      router.replace(resolveAuthNextPath(payload.user.role, nextPath));
      // Stay on "Signing in…" until the next page is there.
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid email or password.");
      setPending(false);
    }
  }

  return (
    <AuthModalShell
      title="Log in"
      description="Use the email and password you registered with."
      closeTo={closeTo}
      mode={mode}
    >
      <form onSubmit={onSubmit} className="flex flex-col gap-4">
        <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
          Email
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2.5"
          />
        </label>
        <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
          Password
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2.5"
          />
        </label>
        {error ? (
          <p className="font-[family-name:var(--font-sans)] text-sm text-red-700" role="alert">
            {error}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={pending}
          className="rounded-xl bg-[var(--accent)] px-4 py-2.5 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
        >
          {pending ? "Signing in…" : "Log in"}
        </button>
      </form>

      <p className="mt-6 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        <Link
          href={withNextQuery("/password-reset", nextPath)}
          className="text-[var(--accent)] underline"
        >
          Forgot password?
        </Link>
        {" · "}
        <Link
          href={withNextQuery("/register", nextPath)}
          replace
          className="text-[var(--accent)] underline"
        >
          Create account
        </Link>
      </p>
    </AuthModalShell>
  );
}
