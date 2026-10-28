import Link from "next/link";

import { SELF_SERVE_PROMISE } from "@/lib/browse";
import { SCOUT_PROMISE_BANNER } from "@/lib/scouts";

export default function VerificationDisclaimerPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight">
        Verification disclaimer
      </h1>
      <p className="mt-4 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Nestfind verifies poster identity documents before listings go live. A
        Verified Poster badge means we reviewed ID materials — it is not a
        guarantee of property condition, landlord behaviour, or lease outcome.
        It also does not mean Nestfind performed a live-capture or liveness
        check.
      </p>
      <section className="mt-10 font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
        <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          What verification covers
        </h2>
        <ul className="mt-3 list-disc space-y-2 pl-5">
          <li>Manual poster ID and submitted face-photo comparison in Nestfind admin.</li>
          <li>Optional student verification pathways where applicable.</li>
          <li>Admin moderation of listings before publish.</li>
        </ul>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Our promises
        </h2>
        <p className="mt-3">{SELF_SERVE_PROMISE}</p>
        <p className="mt-3">{SCOUT_PROMISE_BANNER}</p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Your responsibility
        </h2>
        <p className="mt-3">
          Always attend a viewing before paying rent or deposits. Use the one-tap
          report control if someone asks for money before a viewing or if a
          listing looks fake. Nestfind may resolve reports and take listing
          action; we do not replace police or legal advice.
        </p>
      </section>
      <Link
        href="/"
        className="mt-12 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
      >
        Back to Nestfind
      </Link>
    </main>
  );
}
