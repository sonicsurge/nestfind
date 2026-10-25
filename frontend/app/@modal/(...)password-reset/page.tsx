"use client";

import { Suspense } from "react";

import { PasswordResetForm } from "@/app/(auth)/_components/PasswordResetForm";

export default function InterceptedPasswordResetPage() {
  return (
    <Suspense fallback={null}>
      <PasswordResetForm mode="overlay" />
    </Suspense>
  );
}
