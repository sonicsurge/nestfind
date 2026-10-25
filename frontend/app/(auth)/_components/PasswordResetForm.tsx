"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";

import {
  AuthModalShell,
  type AuthModalMode,
  safeNextPath,
  withNextQuery,
} from "@/app/(auth)/_components/AuthModalShell";
import { requestPasswordReset } from "@/lib/auth";

type Props = {
  mode?: AuthModalMode;
};

export function PasswordResetForm({ mode = "page" }: Props) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const nextPath = safeNextPath(searchParams.get("next"));
  const closeTo = nextPath ?? "/";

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
    <AuthModalShell
      title="Reset password"
      description="We will email a reset link if that address has an account. Locally, check the Django console for the link."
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
          className="rounded-xl bg-[var(--accent)] px-4 py-2.5 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
        >
          {pending ? "Sending…" : "Send reset link"}
        </button>
      </form>

      <p className="mt-6 text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
        {mode === "overlay" ? (
          <button
            type="button"
            onClick={() => {
              router.back();
            }}
            className="text-[var(--accent)] underline"
          >
            Back to login
          </button>
        ) : (
          <Link
            href={withNextQuery("/login", nextPath)}
            className="text-[var(--accent)] underline"
          >
            Back to login
          </Link>
        )}
      </p>
    </AuthModalShell>
  );
}
