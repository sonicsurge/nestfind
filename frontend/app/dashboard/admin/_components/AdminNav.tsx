"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS: { href: string; label: string; exact?: boolean }[] = [
  { href: "/dashboard/admin", label: "Briefs & fees", exact: true },
  { href: "/dashboard/admin/listings", label: "Listings" },
  { href: "/dashboard/admin/disclosures", label: "Disclosure access" },
  { href: "/dashboard/admin/reports", label: "Reports" },
  { href: "/dashboard/admin/verification", label: "Poster verification" },
  { href: "/dashboard/admin/security", label: "Login lockouts" },
];

export function AdminNav() {
  const pathname = usePathname();
  return (
    <nav className="mt-6 flex flex-wrap gap-3 font-[family-name:var(--font-sans)] text-sm">
      {LINKS.map((link) => {
        const active = link.exact
          ? pathname === link.href
          : pathname.startsWith(link.href);
        return (
          <Link
            key={link.href}
            href={link.href}
            className={
              active
                ? "rounded bg-[var(--accent)] px-3 py-1.5 text-white"
                : "rounded border border-[var(--muted)]/30 px-3 py-1.5 text-[var(--muted)] hover:text-[var(--accent)]"
            }
          >
            {link.label}
          </Link>
        );
      })}
    </nav>
  );
}
