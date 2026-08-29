import Link from "next/link";

export default function Home() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center px-6">
      <h1 className="font-[family-name:var(--font-display)] text-5xl tracking-tight text-[var(--foreground)] sm:text-6xl">
        Nestfind
      </h1>
      <p className="mt-4 max-w-md text-center font-[family-name:var(--font-sans)] text-base text-[var(--muted)]">
        Student housing near Kenyan universities. Register or log in to continue.
      </p>
      <div className="mt-8 flex gap-4 font-[family-name:var(--font-sans)] text-sm">
        <Link
          href="/register"
          className="rounded bg-[var(--accent)] px-4 py-2 text-white"
        >
          Register
        </Link>
        <Link
          href="/login"
          className="rounded border border-[var(--accent)] px-4 py-2 text-[var(--accent)]"
        >
          Log in
        </Link>
      </div>
    </main>
  );
}
