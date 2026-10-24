"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  useEffect,
  useId,
  useRef,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { lockBodyScroll, unlockBodyScroll } from "@/lib/body-scroll-lock";

export type DashboardHubMode = "overlay" | "page";

type Props = {
  title: string;
  description?: ReactNode;
  mode?: DashboardHubMode;
  /** Header actions (e.g. Log out), shown opposite the close control. */
  headerAction?: ReactNode;
  children: ReactNode;
};

export function DashboardHubShell({
  title,
  description,
  mode = "page",
  headerAction,
  children,
}: Props) {
  const router = useRouter();
  const dialogRef = useRef<HTMLDivElement | null>(null);
  const titleId = useId();
  const descId = useId();

  function close() {
    if (mode === "overlay") {
      router.back();
      return;
    }
    router.push("/");
  }

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        if (mode === "overlay") {
          router.back();
        } else {
          router.push("/");
        }
      }
    }
    document.addEventListener("keydown", onKeyDown);
    lockBodyScroll();
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      unlockBodyScroll();
    };
  }, [mode, router]);

  useEffect(() => {
    const root = dialogRef.current;
    if (!root) return;
    const focusable = root.querySelector<HTMLElement>(
      'a[href], button:not([disabled]), input:not([type="hidden"]), select, textarea',
    );
    focusable?.focus();
  }, []);

  function onDialogKeyDown(event: ReactKeyboardEvent<HTMLDivElement>) {
    if (event.key !== "Tab" || !dialogRef.current) return;
    const nodes = [
      ...dialogRef.current.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([type="hidden"]), select, textarea',
      ),
    ].filter((el) => !el.hasAttribute("disabled") && el.tabIndex !== -1);
    if (nodes.length === 0) return;
    const first = nodes[0];
    const last = nodes[nodes.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  }

  const dialog = (
    <div
      className="fixed inset-0 z-[1100] flex items-end justify-center bg-[color-mix(in_srgb,var(--foreground)_45%,transparent)] p-4 backdrop-blur-[2px] sm:items-center"
      onClick={close}
    >
      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={description ? descId : undefined}
        className="relative flex max-h-[min(90vh,40rem)] w-full max-w-lg flex-col overflow-hidden rounded-3xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_96%,white)] p-5 shadow-lg sm:p-6"
        onClick={(event) => event.stopPropagation()}
        onKeyDown={onDialogKeyDown}
      >
        <div className="flex shrink-0 items-start justify-between gap-3 pr-10">
          <Link
            href="/"
            className="font-[family-name:var(--font-display)] text-xl tracking-tight text-[var(--foreground)]"
          >
            Nestfind
          </Link>
          {headerAction}
        </div>
        <button
          type="button"
          onClick={close}
          aria-label="Close"
          className="absolute right-4 top-4 flex h-9 w-9 items-center justify-center rounded-full text-[var(--muted)] transition hover:bg-[color-mix(in_srgb,var(--accent)_10%,transparent)] hover:text-[var(--foreground)]"
        >
          <span aria-hidden className="text-xl leading-none">
            ×
          </span>
        </button>

        <h1
          id={titleId}
          className="mt-5 shrink-0 font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]"
        >
          {title}
        </h1>
        {description ? (
          <div
            id={descId}
            className="mt-2 shrink-0 font-[family-name:var(--font-sans)] text-sm leading-snug text-[var(--muted)]"
          >
            {description}
          </div>
        ) : null}

        <div className="mt-4 min-h-0 flex-1 overflow-y-auto">{children}</div>
      </div>
    </div>
  );

  if (mode === "overlay") {
    return dialog;
  }

  return (
    <div className="relative min-h-screen">
      <div aria-hidden className="pointer-events-none select-none">
        <PublicHeader />
        <div className="relative mx-auto flex min-h-[calc(100vh-4rem)] max-w-5xl flex-col items-center justify-center px-4 py-16 sm:px-6">
          <div className="pointer-events-none absolute inset-x-0 top-8 -z-10 mx-auto h-[55vh] max-w-4xl rounded-[40%] bg-[radial-gradient(ellipse_at_center,#c5d9cf_0%,transparent_70%)] opacity-70" />
          <p className="font-[family-name:var(--font-display)] text-3xl tracking-tight text-[var(--foreground)] opacity-40 sm:text-4xl">
            Nestfind
          </p>
          <p className="mt-4 max-w-md text-center font-[family-name:var(--font-sans)] text-base text-[var(--muted)] opacity-40">
            Find a home near campus, or anywhere in town.
          </p>
          <div className="mt-10 grid w-full max-w-xl grid-cols-2 gap-4 opacity-35">
            <div className="min-h-[7rem] rounded-2xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_70%,white)]" />
            <div className="min-h-[7rem] rounded-2xl border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_70%,white)]" />
          </div>
        </div>
      </div>
      {dialog}
    </div>
  );
}
