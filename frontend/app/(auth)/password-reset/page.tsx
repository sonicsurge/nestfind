"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";

import { requestPasswordReset } from "@/lib/auth";

export default function PasswordResetPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setMessage(null);
    setPending(true);
    try {
      const detail = await requestPasswordReset(email);
      setMessage(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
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
        Reset password
      </h1>
      <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        We will email a reset link if that address has an account. Locally, check
        the Django console for the link.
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
        {error ? (
          <p className="font-[family-name:var(--font-sans)] text-sm text-red-700" role="alert">
            {error}
          </p>
        ) : null}
        {message ? (
          <p className="font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]">
            {message}
          </p>
        ) : null}
        <button
          type="submit"
          disabled={pending}
          className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
        >
          {pending ? "Sending…" : "Send reset link"}
        </button>
      </form>

      <p className="mt-6 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        <Link href="/login" className="text-[var(--accent)] underline">
          Back to login
        </Link>
      </p>
    </main>
  );
}
