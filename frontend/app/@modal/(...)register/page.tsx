"use client";

import { Suspense } from "react";

import { RegisterForm } from "@/app/(auth)/_components/RegisterForm";

export default function InterceptedRegisterPage() {
  return (
    <Suspense fallback={null}>
      <RegisterForm mode="overlay" />
    </Suspense>
  );
}
