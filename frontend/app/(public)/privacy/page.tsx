import Link from "next/link";

export default function PrivacyPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight">
        Privacy
      </h1>
      <p className="mt-4 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Nestfind collects account details you provide (email, phone, role) and
        listing or brief information needed to operate the marketplace and scout
        pipeline.
      </p>
      <section className="mt-10 font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
        <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          What we store
        </h2>
        <ul className="mt-3 list-disc space-y-2 pl-5">
          <li>Account identity and role (seeker, student, poster, scout, admin).</li>
          <li>Listing content and photos posted by verified posters.</li>
          <li>Housing briefs and stage notes for scout-assisted clients.</li>
          <li>
            Poster identity documents for verification — stored in a private vault
            and reviewed only by Nestfind admins. A submitted face photo is used
            for manual comparison with the ID; Nestfind does not use live
            capture, facial recognition, or a biometric vendor in v1.
          </li>
          <li>Reports you submit about listings that break our rules.</li>
        </ul>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Sharing
        </h2>
        <p className="mt-3">
          Public listing pages do not show poster or caretaker contact. Seekers
          request a scout through a housing brief instead. Parent/guardian share
          links expose a narrow read-only brief summary — never IDs, emails, or
          payment fields.
        </p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Contact
        </h2>
        <p className="mt-3">
          For privacy questions or deletion support, email {" "}
          <a className="text-[var(--accent)] underline" href={`mailto:${process.env.NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL ?? "support@nestfind.local"}`}>
            {process.env.NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL ?? "support@nestfind.local"}
          </a>.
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
