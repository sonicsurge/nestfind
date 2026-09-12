import Link from "next/link";

export default function LandingPage() {
  return (
    <main className="relative mx-auto flex min-h-[calc(100vh-8rem)] max-w-5xl flex-col justify-center px-4 py-16 sm:px-6">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-8 -z-10 mx-auto h-[55vh] max-w-4xl rounded-[40%] bg-[radial-gradient(ellipse_at_center,#c5d9cf_0%,transparent_70%)] opacity-70"
      />
      <p className="font-[family-name:var(--font-display)] text-5xl tracking-tight text-[var(--foreground)] sm:text-6xl md:text-7xl">
        Nestfind
      </p>
      <h1 className="mt-4 max-w-xl font-[family-name:var(--font-sans)] text-lg text-[var(--muted)] sm:text-xl">
        Find a place near campus — or anywhere in town — from verified posters.
      </h1>
      <div className="mt-10 flex flex-col gap-3 sm:flex-row sm:gap-4">
        <Link
          href="/browse/student"
          className="rounded bg-[var(--accent)] px-6 py-3 text-center font-[family-name:var(--font-sans)] text-base text-white transition hover:brightness-110"
        >
          I&apos;m a student
        </Link>
        <Link
          href="/browse/general"
          className="rounded border border-[var(--accent)] px-6 py-3 text-center font-[family-name:var(--font-sans)] text-base text-[var(--accent)] transition hover:bg-[color-mix(in_srgb,var(--accent)_8%,transparent)]"
        >
          Browse generally
        </Link>
      </div>
    </main>
  );
}
