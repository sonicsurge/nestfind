"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import {
  dashboardPathForRole,
  register,
  storeAuth,
  type PosterType,
} from "@/lib/auth";

type SignupRole = "seeker" | "student" | "poster";

export default function RegisterPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<SignupRole>("seeker");
  const [posterType, setPosterType] = useState<PosterType>("landlord");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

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
      router.push(dashboardPathForRole(payload.user.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center px-6 py-12">
      <Link
        href="/"
        className="font-[family-name:var(--font-display)] text-3xl text-[var(--foreground)]"
      >
        Nestfind
      </Link>
      <h1 className="mt-8 font-[family-name:var(--font-display)] text-2xl">
        Create account
      </h1>
      <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Sign up as Seeker, Student, or Poster. Scout and Admin are invite-only.
      </p>

      <form onSubmit={onSubmit} className="mt-8 flex flex-col gap-4">
        <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
          Email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
          />
        </label>
        <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
          Password
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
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
              className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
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
          className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
        >
          {pending ? "Creating…" : "Register"}
        </button>
      </form>

      <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Already have an account?{" "}
        <Link href="/login" className="text-[var(--accent)] underline">
          Log in
        </Link>
      </p>
    </main>
  );
}
