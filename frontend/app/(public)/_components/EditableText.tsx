"use client";

import { useState, type MouseEvent } from "react";

import { patchCopy, refreshContent } from "@/lib/content";
import { useCopy, useCopyMeta, useIsAdmin } from "@/lib/content-hooks";

type Props = {
  copyKey: string;
  fallback: string;
  className?: string;
};

function stop(event: MouseEvent) {
  event.stopPropagation();
}

export function EditableText({ copyKey, fallback, className }: Props) {
  const text = useCopy(copyKey, fallback);
  const meta = useCopyMeta(copyKey);
  const isAdmin = useIsAdmin();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(text);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  const canEdit = isAdmin && !meta.locked;

  function open(event: MouseEvent<HTMLButtonElement>) {
    event.preventDefault();
    event.stopPropagation();
    setDraft(text);
    setError("");
    setEditing(true);
  }

  async function save(event: MouseEvent<HTMLButtonElement>) {
    event.preventDefault();
    event.stopPropagation();
    setPending(true);
    setError("");
    try {
      await patchCopy(copyKey, draft);
      await refreshContent();
      setEditing(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save that change.");
    } finally {
      setPending(false);
    }
  }

  if (!canEdit) {
    return <span className={className}>{text}</span>;
  }

  if (editing) {
    const long = meta.maxLength > 300;
    return (
      <span className={`inline-grid max-w-full gap-2 ${className ?? ""}`} onClick={stop}>
        {long ? (
          <textarea
            value={draft}
            maxLength={meta.maxLength}
            rows={4}
            onChange={(event) => setDraft(event.target.value)}
            className="w-full rounded border border-[color-mix(in_srgb,var(--accent)_35%,transparent)] bg-white/80 px-2 py-1 font-[family-name:var(--font-sans)] text-sm text-[var(--foreground)]"
          />
        ) : (
          <input
            value={draft}
            maxLength={meta.maxLength}
            onChange={(event) => setDraft(event.target.value)}
            className="w-full rounded border border-[color-mix(in_srgb,var(--accent)_35%,transparent)] bg-white/80 px-2 py-1 font-[family-name:var(--font-sans)] text-inherit text-[var(--foreground)]"
          />
        )}
        <span className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={pending}
            onClick={(event) => void save(event)}
            className="rounded bg-[var(--accent)] px-2.5 py-1 font-[family-name:var(--font-sans)] text-xs text-white disabled:opacity-60"
          >
            {pending ? "Saving…" : "Save"}
          </button>
          <button
            type="button"
            onClick={(event) => {
              event.preventDefault();
              event.stopPropagation();
              setEditing(false);
            }}
            className="rounded border border-[var(--accent)] px-2.5 py-1 font-[family-name:var(--font-sans)] text-xs text-[var(--accent)]"
          >
            Cancel
          </button>
        </span>
        {error ? (
          <span className="font-[family-name:var(--font-sans)] text-xs text-red-700">
            {error}
          </span>
        ) : null}
      </span>
    );
  }

  return (
    <span className={`group/edit inline ${className ?? ""}`}>
      {text}
      <button
        type="button"
        onClick={open}
        aria-label="Edit text"
        className="ml-1.5 inline-flex h-6 w-6 translate-y-0.5 items-center justify-center rounded border border-transparent text-[var(--accent)] opacity-0 transition group-hover/edit:opacity-100 group-focus-within/edit:opacity-100 hover:border-[var(--accent)] focus-visible:opacity-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]"
      >
        <svg aria-hidden viewBox="0 0 24 24" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.75">
          <path d="M4 20h4l10-10-4-4L4 16v4Z" />
          <path d="m13 7 4 4" />
        </svg>
      </button>
    </span>
  );
}
