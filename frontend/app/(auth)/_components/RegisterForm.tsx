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
  logout,
  register,
  resolveAuthNextPath,
  type AuthUser,
  type PosterType,
} from "@/lib/auth";

type SignupRole = "seeker" | "student" | "poster";

type Props = {
  mode?: AuthModalMode;
};

function parseSignupRole(raw: string | null): SignupRole | null {
  if (raw === "seeker" || raw === "student" || raw === "poster") return raw;
  return null;
}

export function RegisterForm({ mode = "page" }: Props) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const roleParam = parseSignupRole(searchParams.get("role"));
  const posterIntent =
    roleParam === "poster" ||
    nextPath === "/dashboard/poster" ||
    (nextPath?.startsWith("/dashboard/poster/") ?? false);
  const seekerIntent = roleParam === "seeker";
  const closeTo = nextPath ?? "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<SignupRole>(roleParam ?? "seeker");
  const [posterType, setPosterType] = useState<PosterType>("landlord");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [blockingUser, setBlockingUser] = useState<AuthUser | null>(null);
  const [blockingKind, setBlockingKind] = useState<"poster" | "seeker" | null>(
    null,
  );

  useEffect(() => {
    if (roleParam) setRole(roleParam);
  }, [roleParam]);

  useEffect(() => {
    if (!getAccessToken()) {
      setBlockingUser(null);
      setBlockingKind(null);
      return;
    }
    const user = getStoredUser();
    if (!user) return;

    if (posterIntent) {
      if (user.role === "poster") {
        router.replace(resolveAuthNextPath(user.role, nextPath));
        return;
      }
      setBlockingUser(user);
      setBlockingKind("poster");
      return;
    }

    if (seekerIntent) {
      if (user.role === "seeker" || user.role === "student") {
        router.replace(resolveAuthNextPath(user.role, nextPath));
        return;
      }
      setBlockingUser(user);
      setBlockingKind("seeker");
      return;
    }

    router.replace(resolveAuthNextPath(user.role, nextPath));
  }, [nextPath, posterIntent, seekerIntent, router]);

  async function onLogoutForRoleSignup() {
    await logout({ redirect: false });
    setBlockingUser(null);
    setBlockingKind(null);
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      await register({
        email,
        password,
        role,
        ...(role === "poster" ? { poster_type: posterType } : {}),
      });
      // Generic 202 — never auto-login; same path for new and duplicate emails.
      router.replace(withNextQuery("/login", nextPath));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setPending(false);
    }
  }

  if (blockingUser && blockingKind === "poster") {
    return (
      <AuthModalShell
        title="Poster account required"
        description="Listing homes needs a Poster account. Log out of your current session, then register as a Poster."
        closeTo="/"
        mode={mode}
      >
        <p className="font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          You are signed in as <strong>{blockingUser.email}</strong> (
          {blockingUser.role}).
        </p>
        <button
          type="button"
          onClick={() => void onLogoutForRoleSignup()}
          className="mt-6 w-full rounded-xl bg-[var(--accent)] px-4 py-2.5 font-[family-name:var(--font-sans)] text-white"
        >
          Log out to sign up as Poster
        </button>
        <p className="mt-4 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <Link href="/" className="text-[var(--accent)] underline">
            Back to Nestfind
          </Link>
        </p>
      </AuthModalShell>
    );
  }

  if (blockingUser && blockingKind === "seeker") {
    return (
      <AuthModalShell
        title="Seeker account required"
        description="Requesting a scout needs a Seeker account. Log out of your current session, then register as a Seeker. Student signup remains available on the register form for campus hunters."
        closeTo={closeTo}
        mode={mode}
      >
        <p className="font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          You are signed in as <strong>{blockingUser.email}</strong> (
          {blockingUser.role}).
        </p>
        <button
          type="button"
          onClick={() => void onLogoutForRoleSignup()}
          className="mt-6 w-full rounded-xl bg-[var(--accent)] px-4 py-2.5 font-[family-name:var(--font-sans)] text-white"
        >
          Log out to sign up as Seeker
        </button>
        <p className="mt-4 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <Link href="/" className="text-[var(--accent)] underline">
            Back to Nestfind
          </Link>
        </p>
      </AuthModalShell>
    );
  }

  return (
    <AuthModalShell
      title="Create account"
      description={
        posterIntent
          ? "Create a Poster account to list homes. Scout and Admin are invite-only."
          : seekerIntent
            ? "Create a Seeker account to request a scout. Student signup is also available below."
            : "Sign up as Seeker, Student, or Poster. Scout and Admin are invite-only."
      }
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
            minLength={8}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2.5"
          />
        </label>
        <fieldset className="flex flex-col gap-2 font-[family-name:var(--font-sans)] text-sm">
          <legend>I am a…</legend>
          {(
            [
              ["seeker", "Seeker"],
              ["student", "Student"],
              ["poster", "Poster"],
            ] as const
          ).map(([value, label]) => (
            <label key={value} className="flex items-center gap-2">
              <input
                type="radio"
                name="role"
                value={value}
                checked={role === value}
                onChange={() => setRole(value)}
              />
              {label}
            </label>
          ))}
        </fieldset>
        {role === "poster" ? (
          <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
            Poster type
            <select
              value={posterType}
              onChange={(e) => setPosterType(e.target.value as PosterType)}
              className="rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3 py-2.5"
            >
              <option value="landlord">Landlord</option>
              <option value="agent">Agent</option>
            </select>
          </label>
        ) : null}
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
          {pending ? "Creating…" : "Register"}
        </button>
      </form>

      <p className="mt-6 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Already have an account?{" "}
        <Link
          href={withNextQuery("/login", nextPath)}
          replace
          className="text-[var(--accent)] underline"
        >
          Log in
        </Link>
      </p>
    </AuthModalShell>
  );
}
