"use client";

import { Suspense } from "react";

import { PasswordResetForm } from "@/app/(auth)/_components/PasswordResetForm";

export default function PasswordResetPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto flex min-h-screen items-center justify-center px-6 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading…
        </main>
      }
    >
      <PasswordResetForm mode="page" />
    </Suspense>
  );
}
