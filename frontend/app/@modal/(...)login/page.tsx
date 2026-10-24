"use client";

import { Suspense } from "react";

import { LoginForm } from "@/app/(auth)/_components/LoginForm";

export default function InterceptedLoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm mode="overlay" />
    </Suspense>
  );
}
