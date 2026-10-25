"use client";

import { Suspense, use } from "react";

import { BriefChatPage } from "@/app/dashboard/_components/BriefChatPage";

export default function ScoutBriefChatRoute({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  return (
    <Suspense
      fallback={
        <main className="flex min-h-screen items-center justify-center font-[family-name:var(--font-sans)] text-[var(--muted)]">
          Loading chat…
        </main>
      }
    >
      <BriefChatPage role="scout" briefId={id} />
    </Suspense>
  );
}
