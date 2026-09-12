import Link from "next/link";

import { SELF_SERVE_PROMISE } from "@/lib/browse";
import { PROMISE_BANNER, SCOUT_PROMISE_BANNER } from "@/lib/scouts";

export default function TermsPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight">
        Terms of use
      </h1>
      <p className="mt-4 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Nestfind helps seekers find housing from verified posters, and optionally
        through a scout-assisted path. By using Nestfind you agree to use the
        platform honestly and not to solicit payment before a viewing.
      </p>
      <section className="mt-10 font-[family-name:var(--font-sans)] text-sm leading-relaxed">
        <h2 className="font-[family-name:var(--font-display)] text-xl">
          Self-serve browsing
        </h2>
        <p className="mt-3 text-[var(--muted)]">{SELF_SERVE_PROMISE}</p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl">
          Scout-assisted housing
        </h2>
        <p className="mt-3 text-[var(--muted)]">{SCOUT_PROMISE_BANNER}</p>
        <p className="mt-3 text-[var(--muted)]">{PROMISE_BANNER}</p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl">
          Payments in v1
        </h2>
        <p className="mt-3 text-[var(--muted)]">
          Scout service fees and landlord commissions may be recorded manually by
          Nestfind ops. Automated M-Pesa STK is not part of v1. Tenants are never
          charged a platform commission.
        </p>
      </section>
      <p className="mt-12 font-[family-name:var(--font-sans)] text-sm">
        <Link href="/" className="text-[var(--accent)] underline">
          Back to Nestfind
        </Link>
      </p>
    </main>
  );
}
