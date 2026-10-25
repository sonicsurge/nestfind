"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { getAccessToken, getStoredUser, type Role } from "@/lib/auth";

const className =
  "rounded-full border border-[color-mix(in_srgb,var(--accent)_35%,transparent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)] transition hover:border-[var(--accent)] hover:text-[var(--accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]";

const POSTER_HUB = "/dashboard/poster";
const LOGIN_POSTER = `/login?next=${encodeURIComponent(POSTER_HUB)}`;
const REGISTER_POSTER = `/register?role=poster&next=${encodeURIComponent(POSTER_HUB)}`;

function hrefForRole(role: Role | null, hasToken: boolean): string {
  if (!hasToken || !role) return LOGIN_POSTER;
  if (role === "poster") return POSTER_HUB;
  return REGISTER_POSTER;
}

/** Landing “For posters”: login (anon), poster hub (poster), or register-as-poster (other roles). */
export function ForPostersCta() {
  const [href, setHref] = useState(LOGIN_POSTER);

  useEffect(() => {
    const hasToken = !!getAccessToken();
    const role = getStoredUser()?.role ?? null;
    setHref(hrefForRole(role, hasToken));
  }, []);

  return (
    <Link href={href} className={className}>
      For posters
    </Link>
  );
}
