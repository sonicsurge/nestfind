import type { Metadata } from "next";
import Link from "next/link";

import { EditableText } from "@/app/(public)/_components/EditableText";
import { ForPostersCta } from "@/app/(public)/_components/ForPostersCta";
import { OpenLoginOnHome } from "@/app/(public)/_components/OpenLoginOnHome";
import { COPY } from "@/lib/content-defaults";

export const metadata: Metadata = {
  title: "Student housing and homes in Nairobi and Kiambu | Nestfind",
  description:
    "Find a room or a house from verified posters. Students start near campus. Everyone else starts from an area in Nairobi or Kiambu.",
};

const cardClassName =
  "group flex min-h-[11rem] flex-col rounded-2xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_70%,white)] p-6 transition-[border-color,background-color] duration-150 hover:border-[var(--accent)] hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:border-[var(--accent)] focus-visible:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]";

function HouseIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-4 w-4"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M3 10.5 12 3l9 7.5" />
      <path d="M5 9.5V21h14V9.5" />
      <path d="M9 21v-6h6v6" />
    </svg>
  );
}

function GraduationCapIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-5 w-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M22 10 12 5 2 10l10 5 10-5Z" />
      <path d="M6 12.5v4.2c0 .4.9 1.5 6 1.5s6-1.1 6-1.5v-4.2" />
      <path d="M22 10v6" />
    </svg>
  );
}

function PersonIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-5 w-5"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <circle cx="12" cy="8" r="3.5" />
      <path d="M5 20c1.5-3.5 4-5 7-5s5.5 1.5 7 5" />
    </svg>
  );
}

function ShieldIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      className="h-3.5 w-3.5 shrink-0 text-[var(--accent)]"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.75"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12 3 5 6v5c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6l-7-3Z" />
      <path d="m9 12 2 2 4-4" />
    </svg>
  );
}

export default function LandingPage() {
  return (
    <main className="relative mx-auto flex min-h-[calc(100vh-8rem)] max-w-5xl flex-col justify-center px-4 py-12 sm:px-6 sm:py-16">
      <OpenLoginOnHome />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-8 -z-10 mx-auto h-[55vh] max-w-4xl rounded-[40%] bg-[radial-gradient(ellipse_at_center,#c5d9cf_0%,transparent_70%)] opacity-70"
      />

      <div className="mb-8 flex justify-end sm:absolute sm:right-6 sm:top-6 sm:mb-0 sm:z-10">
        <ForPostersCta />
      </div>

      <div className="mx-auto flex w-full max-w-3xl flex-col items-center text-center">
        <div className="flex flex-col items-center gap-3">
          <span
            aria-hidden
            className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--accent)] text-white"
          >
            <HouseIcon />
          </span>
          <p className="font-[family-name:var(--font-display)] text-2xl tracking-tight text-[var(--foreground)] sm:text-3xl">
            Nestfind
          </p>
        </div>

        <h1 className="mt-8 max-w-2xl font-[family-name:var(--font-display)] text-4xl tracking-tight text-[var(--foreground)] sm:text-5xl">
          <EditableText
            copyKey="landing.headline"
            fallback={COPY.landingHeadline}
          />
        </h1>
        <p className="mt-4 max-w-xl font-[family-name:var(--font-sans)] text-base text-[var(--muted)] sm:text-lg">
          <EditableText
            copyKey="landing.subtitle"
            fallback={COPY.landingSubtitle}
          />
        </p>

        <div className="mt-10 grid w-full grid-cols-1 gap-4 text-left sm:grid-cols-2">
          <Link href="/browse/student" className={cardClassName}>
            <span
              aria-hidden
              className="flex h-10 w-10 items-center justify-center rounded-xl bg-[color-mix(in_srgb,var(--accent)_12%,transparent)] text-[var(--accent)]"
            >
              <GraduationCapIcon />
            </span>
            <h2 className="mt-4 font-[family-name:var(--font-sans)] text-lg font-semibold text-[var(--foreground)]">
              <EditableText
                copyKey="landing.student_title"
                fallback={COPY.studentTitle}
              />
            </h2>
            <p className="mt-2 flex-1 font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
              <EditableText
                copyKey="landing.student_body"
                fallback={COPY.studentBody}
              />
            </p>
            <span className="mt-4 inline-flex items-center gap-1 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]">
              Find student housing
              <span
                aria-hidden
                className="transition-transform duration-150 group-hover:translate-x-1 group-focus-visible:translate-x-1 motion-reduce:transition-none motion-reduce:group-hover:translate-x-0 motion-reduce:group-focus-visible:translate-x-0"
              >
                →
              </span>
            </span>
          </Link>

          <Link href="/browse/general" className={cardClassName}>
            <span
              aria-hidden
              className="flex h-10 w-10 items-center justify-center rounded-xl bg-[color-mix(in_srgb,var(--accent)_12%,transparent)] text-[var(--accent)]"
            >
              <PersonIcon />
            </span>
            <h2 className="mt-4 font-[family-name:var(--font-sans)] text-lg font-semibold text-[var(--foreground)]">
              <EditableText
                copyKey="landing.home_title"
                fallback={COPY.homeTitle}
              />
            </h2>
            <p className="mt-2 flex-1 font-[family-name:var(--font-sans)] text-sm leading-relaxed text-[var(--muted)]">
              <EditableText copyKey="landing.home_body" fallback={COPY.homeBody} />
            </p>
            <span className="mt-4 inline-flex items-center gap-1 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]">
              Start your search
              <span
                aria-hidden
                className="transition-transform duration-150 group-hover:translate-x-1 group-focus-visible:translate-x-1 motion-reduce:transition-none motion-reduce:group-hover:translate-x-0 motion-reduce:group-focus-visible:translate-x-0"
              >
                →
              </span>
            </span>
          </Link>
        </div>

        <p className="mt-8 flex items-center justify-center gap-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          <ShieldIcon />
          <EditableText
            copyKey="landing.verified_line"
            fallback={COPY.verifiedLine}
          />
        </p>
      </div>
    </main>
  );
}
