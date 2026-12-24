"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";

import { EditableText } from "@/app/(public)/_components/EditableText";
import {
  createLegalSection,
  deleteLegalSection,
  refreshContent,
  type LegalSection,
} from "@/lib/content";
import {
  COPY,
  DISCLAIMER_SECTIONS,
  PRIVACY_SECTIONS,
  TERMS_SECTIONS,
} from "@/lib/content-defaults";
import { useContent, useIsAdmin } from "@/lib/content-hooks";

const backClassName =
  "mt-12 inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]";

export function SectionBlock({ section, first }: { section: LegalSection; first?: boolean }) {
  const isAdmin = useIsAdmin();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const listItems = section.paragraphs.filter((item) => item.style === "list");
  const prose = section.paragraphs.filter((item) => item.style !== "list");

  async function remove() {
    if (!window.confirm("Remove this section?")) return;
    setPending(true);
    setError("");
    try {
      await deleteLegalSection(section.id);
      await refreshContent();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove that section.");
    } finally {
      setPending(false);
    }
  }

  return (
    <div className={first ? "" : "mt-8"}>
      <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
        <EditableText copyKey={section.heading_key} fallback={section.heading} />
      </h2>
      {listItems.length ? (
        <ul className="mt-3 list-disc space-y-2 pl-5">
          {listItems.map((item) => (
            <li key={item.key}>
              <EditableText copyKey={item.key} fallback={item.text} />
            </li>
          ))}
        </ul>
      ) : null}
      {prose.map((item) => (
        <p key={item.key} className="mt-3 text-[var(--muted)]">
          <EditableText copyKey={item.key} fallback={item.text} />
        </p>
      ))}
      {isAdmin && section.removable ? (
        <button
          type="button"
          disabled={pending}
          onClick={() => void remove()}
          className="mt-3 font-[family-name:var(--font-sans)] text-xs text-[var(--muted)] underline disabled:opacity-60"
        >
          {pending ? "Removing…" : "Remove section"}
        </button>
      ) : null}
      {error ? <p className="mt-2 text-xs text-red-700">{error}</p> : null}
    </div>
  );
}

export function AddSection({ page }: { page: LegalSection["page"] }) {
  const isAdmin = useIsAdmin();
  const [open, setOpen] = useState(false);
  const [heading, setHeading] = useState("");
  const [body, setBody] = useState("");
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  if (!isAdmin) return null;

  async function save() {
    setPending(true);
    setError("");
    try {
      await createLegalSection({ page, heading, body });
      await refreshContent();
      setHeading("");
      setBody("");
      setOpen(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add that section.");
    } finally {
      setPending(false);
    }
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="mt-8 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
      >
        + Add section
      </button>
    );
  }

  return (
    <div className="mt-8 grid gap-3 border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] p-4">
      <label className="grid gap-1 font-[family-name:var(--font-sans)] text-sm">
        Heading
        <input
          value={heading}
          maxLength={300}
          onChange={(event) => setHeading(event.target.value)}
          className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
        />
      </label>
      <label className="grid gap-1 font-[family-name:var(--font-sans)] text-sm">
        Text
        <textarea
          value={body}
          maxLength={4000}
          rows={4}
          onChange={(event) => setBody(event.target.value)}
          className="rounded border border-[color-mix(in_srgb,var(--accent)_25%,transparent)] bg-white/70 px-3 py-2"
        />
      </label>
      {error ? <p className="text-sm text-red-700">{error}</p> : null}
      <div className="flex gap-2">
        <button
          type="button"
          disabled={pending}
          onClick={() => void save()}
          className="rounded bg-[var(--accent)] px-3 py-1.5 text-sm text-white disabled:opacity-60"
        >
          {pending ? "Saving…" : "Save section"}
        </button>
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="rounded border border-[var(--accent)] px-3 py-1.5 text-sm text-[var(--accent)]"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

export function sectionsFor(
  page: LegalSection["page"],
  fallback: LegalSection[],
  remote: LegalSection[] | undefined,
): LegalSection[] {
  if (!remote) return fallback;
  const found = remote.filter((section) => section.page === page);
  return found.length ? found : fallback;
}

export function LegalShell({
  titleKey,
  title,
  introKey,
  intro,
  children,
}: {
  titleKey: string;
  title: string;
  introKey: string;
  intro: string;
  children: ReactNode;
}) {
  return (
    <main className="mx-auto max-w-3xl px-4 py-12 sm:px-6">
      <h1 className="font-[family-name:var(--font-display)] text-3xl tracking-tight">
        <EditableText copyKey={titleKey} fallback={title} />
      </h1>
      <p className="mt-4 font-[family-name:var(--font-sans)] text-[var(--muted)]">
        <EditableText copyKey={introKey} fallback={intro} />
      </p>
      <section className="mt-10 font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
        {children}
      </section>
      <Link href="/" className={backClassName}>
        Back to Nestfind
      </Link>
    </main>
  );
}

export function StandardLegalPage({
  page,
  titleKey,
  title,
  introKey,
  intro,
  fallback,
}: {
  page: "terms" | "disclaimer";
  titleKey: string;
  title: string;
  introKey: string;
  intro: string;
  fallback: LegalSection[];
}) {
  const content = useContent();
  const sections = sectionsFor(page, fallback, content?.sections);
  return (
    <LegalShell titleKey={titleKey} title={title} introKey={introKey} intro={intro}>
      {sections.map((section, index) => (
        <SectionBlock key={section.id} section={section} first={index === 0} />
      ))}
      <AddSection page={page} />
    </LegalShell>
  );
}

export function TermsDocument() {
  return (
    <StandardLegalPage
      page="terms"
      titleKey="terms.title"
      title={COPY.termsTitle}
      introKey="terms.intro"
      intro={COPY.termsIntro}
      fallback={TERMS_SECTIONS}
    />
  );
}

export function DisclaimerDocument() {
  return (
    <StandardLegalPage
      page="disclaimer"
      titleKey="disclaimer.title"
      title={COPY.disclaimerTitle}
      introKey="disclaimer.intro"
      intro={COPY.disclaimerIntro}
      fallback={DISCLAIMER_SECTIONS}
    />
  );
}

function sectionByKey(
  sections: LegalSection[],
  headingKey: string,
): LegalSection | undefined {
  return sections.find((section) => section.heading_key === headingKey);
}

export function PrivacyDocument({ email }: { email: string }) {
  const content = useContent();
  const sections = sectionsFor("privacy", PRIVACY_SECTIONS, content?.sections);
  const store = sectionByKey(sections, "privacy.store.heading") ?? PRIVACY_SECTIONS[0];
  const sharing = sectionByKey(sections, "privacy.sharing.heading") ?? PRIVACY_SECTIONS[1];
  const cookies = sectionByKey(sections, "privacy.cookies.heading") ?? PRIVACY_SECTIONS[2];
  const added = sections.filter((section) => section.removable);

  return (
    <LegalShell
      titleKey="privacy.title"
      title={COPY.privacyTitle}
      introKey="privacy.intro"
      intro={COPY.privacyIntro}
    >
      <SectionBlock section={store} first />
      <SectionBlock section={sharing} />
      <div className="mt-8">
        <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          <EditableText
            copyKey="privacy.retention.heading"
            fallback="Retention and deletion"
          />
        </h2>
        <p className="mt-3">
          Verification media is retained for 90 days after a final decision.
          Files of removed chat messages and listing photos are deleted right
          away. Audit events are retained for two years. Backups may still hold
          copies until they expire, within 30 days. You can request
          authenticated account erasure from
          <code className="mx-1">POST /api/v1/auth/erasure/</code> with your
          password. Erasure anonymises account data and retains only an
          expiry-dated legal hold or a minimal tombstone where required.
          Safety reports about an account, moderation decisions, viewing
          records and fee audit records are kept, pseudonymised, for two
          years after erasure. Staff accounts may also be erased. The reasons
          staff write for fee, override, assignment and lease actions are
          organisational records and are kept for the same two years.
        </p>
      </div>
      <SectionBlock section={cookies} />
      <div className="mt-8">
        <h2 className="font-[family-name:var(--font-display)] text-xl text-[var(--foreground)]">
          <EditableText copyKey="privacy.contact.heading" fallback="Contact" />
        </h2>
        {email ? (
          <p className="mt-3">
            For privacy questions or help with an erasure request, email{" "}
            <a className="text-[var(--accent)] underline" href={`mailto:${email}`}>
              {email}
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
      </div>
      {added.map((section) => (
        <SectionBlock key={section.id} section={section} />
      ))}
      <AddSection page="privacy" />
    </LegalShell>
  );
}
