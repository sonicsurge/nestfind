import Link from "next/link";

/**
 * Privacy support mailbox must be an explicit build/runtime configuration
 * (PR-9.25 / NF-SEC-046). Never invent a placeholder address.
 */
const privacySupportEmail = (
  process.env.NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL ?? ""
).trim();

if (!privacySupportEmail && process.env.NODE_ENV === "production") {
  throw new Error(
    "NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL must be set for production builds.",
  );
}

export default function PrivacyPage() {
  return (
    <main className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight">
        Privacy
      </h1>
      <p className="mt-4 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        Nestfind uses the information needed to run listings, verification, and
        scout assistance. This page describes the current product controls; it
        is not a substitute for legal advice.
      </p>
      <section className="mt-10 font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
        <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          What we store
        </h2>
        <ul className="mt-3 list-disc space-y-2 pl-5">
          <li>
            Account identity, role, email, phone, session cookies, and
            password-reset records.
          </li>
          <li>
            Listing content and media, including an approximate public pin and a
            protected exact pin.
          </li>
          <li>
            Housing briefs, private scout chat messages/attachments, viewing
            records, and stage history.
          </li>
          <li>
            Poster identity documents for verification — stored in a private
            vault and reviewed only by Nestfind admins. A submitted face photo
            is used for manual comparison with the ID; Nestfind does not use
            live capture, facial recognition, or a biometric vendor in v1.
          </li>
          <li>
            Reports, moderation decisions, and the minimum audit events needed
            to operate the service.
          </li>
        </ul>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Sharing
        </h2>
        <p className="mt-3">
          Public listing pages do not show poster or caretaker contact. A
          staff-issued, revocable grant with an expiry controls both contact and
          an exact pin for the authorised viewing party. Parent/guardian links
          are hashed capabilities and expose only a narrow read-only brief
          summary — never IDs, emails, chat, or payment fields. Nestfind may use
          OpenStreetMap only for already-coarsened public listing pins; we do
          not send private chat or exact viewing coordinates to a map provider.
        </p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Retention and deletion
        </h2>
        <p className="mt-3">
          Verification media is retained for 90 days after a final decision.
          Chat and listing media are removed 30 days after deletion. Audit
          events are retained for two years; backups expire within 30 days. You
          can request authenticated account erasure from
          <code className="mx-1">POST /api/v1/auth/erasure/</code> with your
          password. Erasure anonymises account data and retains only an
          expiry-dated legal hold or a minimal tombstone where required.
        </p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Cookies
        </h2>
        <p className="mt-3">
          Essential session cookies keep you signed in and protect account
          actions. They stay on whether you accept or reject the cookie banner.
          Analytics cookies, used to understand how the site is used, load only
          if you choose Accept. Your choice is stored in this browser; clear
          site data to see the banner again.
        </p>
        <h2 className="mt-8 font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          Contact
        </h2>
        {privacySupportEmail ? (
          <p className="mt-3">
            For privacy questions or help with an erasure request, email{" "}
            <a
              className="text-[var(--accent)] underline"
              href={`mailto:${privacySupportEmail}`}
            >
              {privacySupportEmail}
            </a>
            .
          </p>
        ) : (
          <p className="mt-3 text-[var(--foreground)]" role="alert">
            Privacy support email is not configured. Set{" "}
            <code className="mx-1">NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL</code> to
            the monitored operator mailbox before publishing this page.
          </p>
        )}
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
