"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useState } from "react";

import { dashboardPathForRole, login, storeAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      const payload = await login(email, password);
      storeAuth(payload);
      router.push(dashboardPathForRole(payload.user.role));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invalid email or password.");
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
      <h1 className="mt-8 font-[family-name:var(--font-display)] text-2xl">Log in</h1>
      <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        Use the email and password you registered with.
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
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded border border-[var(--muted)]/30 bg-white/70 px-3 py-2"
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
          className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
        >
          {pending ? "Signing in…" : "Log in"}
        </button>
      </form>

      <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        <Link href="/password-reset" className="text-[var(--accent)] underline">
          Forgot password?
        </Link>
        {" · "}
        <Link href="/register" className="text-[var(--accent)] underline">
          Create account
        </Link>
      </p>
    </main>
  );
}
