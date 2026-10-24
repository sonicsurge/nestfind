"use client";

import { Suspense } from "react";

import { RegisterForm } from "@/app/(auth)/_components/RegisterForm";

export default function RegisterPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto flex min-h-screen items-center justify-center px-6 font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading…
        </main>
      }
    >
      <RegisterForm mode="page" />
    </Suspense>
  );
}
