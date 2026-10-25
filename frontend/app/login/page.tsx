"use client";

import { Suspense } from "react";

import { LoginForm } from "@/app/(auth)/_components/LoginForm";

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto flex min-h-screen items-center justify-center px-6 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading…
        </main>
      }
    >
      <LoginForm mode="page" />
    </Suspense>
  );
}
