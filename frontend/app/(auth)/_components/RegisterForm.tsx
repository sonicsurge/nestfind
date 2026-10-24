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
  dashboardPathForRole,
  getAccessToken,
  getStoredUser,
  register,
  storeAuth,
  type PosterType,
} from "@/lib/auth";

type SignupRole = "seeker" | "student" | "poster";

type Props = {
  mode?: AuthModalMode;
};

export function RegisterForm({ mode = "page" }: Props) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const closeTo = nextPath ?? "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<SignupRole>("seeker");
  const [posterType, setPosterType] = useState<PosterType>("landlord");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (!getAccessToken()) return;
    const user = getStoredUser();
    if (user) {
      router.replace(nextPath ?? dashboardPathForRole(user.role));
    }
  }, [nextPath, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      const payload = await register({
        email,
        password,
        role,
        ...(role === "poster" ? { poster_type: posterType } : {}),
      });
      storeAuth(payload);
      router.replace(nextPath ?? dashboardPathForRole(payload.user.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <AuthModalShell
      title="Create account"
      description="Sign up as Seeker, Student, or Poster. Scout and Admin are invite-only."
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
