"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { safeNextPath } from "@/app/(auth)/_components/AuthModalShell";
import { OPEN_LOGIN_STORAGE_KEY } from "@/lib/auth";

/**
 * After a hard redirect to `/` (e.g. expired session), soft-push `/login` so the
 * intercepting modal opens over the real landing instead of the page-mode stub.
 */
export function OpenLoginOnHome() {
  const router = useRouter();

  useEffect(() => {
    let raw: string | null = null;
    try {
      raw = sessionStorage.getItem(OPEN_LOGIN_STORAGE_KEY);
      if (raw === null) return;
      sessionStorage.removeItem(OPEN_LOGIN_STORAGE_KEY);
    } catch {
      return;
    }

    let next: string | null = null;
    try {
      const parsed = JSON.parse(raw) as { next?: string | null };
      next = safeNextPath(parsed.next ?? null);
    } catch {
      next = null;
    }

    const dest = next
      ? `/login?next=${encodeURIComponent(next)}`
      : "/login";

    router.push(dest);
  }, [router]);

  return null;
}
