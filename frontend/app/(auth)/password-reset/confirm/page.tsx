"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, Suspense, useEffect, useState } from "react";

import { confirmPasswordReset } from "@/lib/auth";

function ConfirmForm() {
  const router = useRouter();
  const params = useSearchParams();
  const uid = params.get("uid") ?? "";
  const token = params.get("token") ?? "";
  const [resetCredentials] = useState({ uid, token });
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  useEffect(() => {
    if (uid && token) {
      window.history.replaceState(null, "", "/password-reset/confirm");
    }
  }, [token, uid]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setPending(true);
    try {
      await confirmPasswordReset({ ...resetCredentials, password });
      router.push("/login");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="mt-8 flex flex-col gap-4">
      {!resetCredentials.uid || !resetCredentials.token ? (
        <p className="font-[family-name:var(--font-sans)] text-sm text-red-700">
          Missing reset token. Open the link from your email (or Django console).
        </p>
      ) : null}
      <label className="flex flex-col gap-1 font-[family-name:var(--font-sans)] text-sm">
        New password
        <input
          type="password"
          required
          minLength={8}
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
        disabled={pending || !resetCredentials.uid || !resetCredentials.token}
        className="rounded bg-[var(--accent)] px-4 py-2 font-[family-name:var(--font-sans)] text-white disabled:opacity-60"
      >
        {pending ? "Saving…" : "Set new password"}
      </button>
    </form>
  );
}

export default function PasswordResetConfirmPage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-md flex-col justify-center px-6 py-12">
      <Link
        href="/"
        className="font-[family-name:var(--font-display)] text-3xl text-[var(--foreground)]"
      >
        Nestfind
      </Link>
      <h1 className="mt-8 font-[family-name:var(--font-display)] text-2xl">
        Choose a new password
      </h1>
      <Suspense
        fallback={
          <p className="mt-8 font-[family-name:var(--font-sans)] text-[var(--muted)]">
            Loading…
          </p>
        }
      >
        <ConfirmForm />
      </Suspense>
    </main>
  );
}
