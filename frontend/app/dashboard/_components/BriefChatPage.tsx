"use client";

import Link from "next/link";
import {
  FormEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { useRouter, useSearchParams } from "next/navigation";

import { PublicHeader } from "@/app/(public)/_components/PublicChrome";
import { ChatLocationPicker } from "@/app/dashboard/_components/ChatLocationPicker";
import {
  downloadChatFile,
  fetchBriefChat,
  sendChatAttachment,
  sendChatText,
  type ChatMessage,
  type ChatQuoteSourceType,
} from "@/lib/chat";
import { getStoredUser } from "@/lib/auth";
import { RequireAuth } from "@/lib/require-auth";
import { formatMoment } from "@/lib/dates";
import { getSeekerBrief } from "@/lib/scouts";

function MessageBubble({
  message,
  mine,
  briefId,
  onReply,
}: {
  message: ChatMessage;
  mine: boolean;
  briefId: string;
  onReply: (m: ChatMessage) => void;
}) {
  return (
    <li className={`flex ${mine ? "justify-end" : "justify-start"}`}>
      <div
        className={`max-w-[85%] rounded-2xl px-3.5 py-2.5 text-sm shadow-sm ${
          mine
            ? "rounded-br-md bg-[var(--accent)] text-white"
            : "rounded-bl-md border border-[color-mix(in_srgb,var(--accent)_18%,transparent)] bg-[color-mix(in_srgb,var(--background)_92%,white)] text-[var(--foreground)]"
        }`}
      >
        {!mine ? (
          <p
            className={`mb-1 text-xs ${mine ? "text-white/80" : "text-[var(--muted)]"}`}
          >
            {message.sender_email}
          </p>
        ) : null}
        {message.quote ? (
          <div
            className={`mb-2 border-l-2 pl-2 text-xs ${
              mine
                ? "border-white/50 text-white/85"
                : "border-[var(--accent)] text-[var(--muted)]"
            }`}
          >
            <p className="font-medium">
              {message.quote.state === "unavailable"
                ? "Original source unavailable"
                : message.quote.source_type === "stage_log"
                  ? `Stage update${message.quote.actor_email ? ` · ${message.quote.actor_email}` : ""}`
                  : message.quote.actor_email || "Chat message"}
            </p>
            {message.quote.state === "available" ? (
              <p className="truncate">
                {message.quote.body || message.quote.kind || "Source record"}
              </p>
            ) : null}
          </div>
        ) : null}
        {message.kind === "location" && message.lat && message.lng ? (
          <p>
            📍 {message.location_label || message.body || "Shared location"}
            <span
              className={`block text-xs ${mine ? "text-white/75" : "text-[var(--muted)]"}`}
            >
              Coordinates shared privately in this chat: {message.lat},{" "}
              {message.lng}
            </span>
          </p>
        ) : message.kind === "image" || message.kind === "file" ? (
          <button
            type="button"
            onClick={() =>
              void downloadChatFile(
                briefId,
                message.id,
                message.body || "attachment",
              )
            }
            className={`underline ${mine ? "text-white" : "text-[var(--accent)]"}`}
          >
            {message.kind === "image" ? "🖼 " : "📎 "}
            {message.body || "Download attachment"}
          </button>
        ) : (
          <p className="whitespace-pre-wrap break-words">{message.body}</p>
        )}
        <div
          className={`mt-1.5 flex items-center justify-between gap-3 text-[0.65rem] ${
            mine ? "text-white/75" : "text-[var(--muted)]"
          }`}
        >
          <span>{formatMoment(message.created_at)}</span>
          <button
            type="button"
            onClick={() => onReply(message)}
            className="underline"
          >
            Reply
          </button>
        </div>
      </div>
    </li>
  );
}

function ChatBody({
  role,
  briefId,
}: {
  role: "seeker" | "student" | "scout";
  briefId: string;
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const chatPath =
    role === "scout"
      ? `/dashboard/scout/briefs/${briefId}/chat`
      : `/dashboard/${role}/briefs/${briefId}/chat`;
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [waitingForScout, setWaitingForScout] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  // Kept apart: a successful check for new messages must not wipe the reason
  // why a message was refused.
  const [sendError, setSendError] = useState<string | null>(null);
  const error = sendError ?? loadError;
  const [pending, setPending] = useState(false);
  const [draft, setDraft] = useState("");
  const [quoteSource, setQuoteSource] = useState<{
    type: ChatQuoteSourceType;
    id: string;
    label: string;
  } | null>(() => {
    const type = searchParams.get("quoteSource");
    const id = searchParams.get("quoteId");
    if (type !== "stage_log" || !id) return null;
    return { type, id, label: "stage update" };
  });
  const [locationOpen, setLocationOpen] = useState(false);
  const listRef = useRef<HTMLUListElement | null>(null);
  const imageInputRef = useRef<HTMLInputElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const quoteParamsStripped = useRef(false);
  const me = getStoredUser();
  const backHref =
    role === "scout"
      ? "/dashboard/scout"
      : `/dashboard/${role}/briefs/${briefId}`;

  const replyBanner = quoteSource
    ? {
        from: quoteSource.label,
        body: "This server-attributed source will be quoted.",
      }
    : null;

  const lastId = useMemo(
    () => (messages.length ? messages[messages.length - 1].id : null),
    [messages],
  );

  const load = useCallback(
    async (after?: string | null, replace = false) => {
      try {
        const batch = await fetchBriefChat(briefId, after);
        setLoadError(null);
        setWaitingForScout(false);
        setMessages((prev) => {
          if (replace || !after) {
            // Full reload when after is omitted
            if (!after) return batch;
          }
          const seen = new Set(prev.map((m) => m.id));
          const next = [...prev];
          for (const m of batch) {
            if (!seen.has(m.id)) next.push(m);
          }
          return next;
        });
      } catch (err) {
        // The server refuses the chat until a scout is assigned. Tell the
        // client that, because the brief itself is theirs to read.
        const brief =
          role === "scout" ? null : await getSeekerBrief(briefId).catch(() => null);
        const waiting = brief !== null && !brief.assigned_scout;
        setWaitingForScout(waiting);
        setLoadError(
          waiting
            ? null
            : err instanceof Error
              ? err.message
              : "Could not load chat.",
        );
      } finally {
        setLoaded(true);
      }
    },
    [briefId, role],
  );

  useEffect(() => {
    void load(null, true);
  }, [load]);

  useEffect(() => {
    if (quoteParamsStripped.current) return;
    if (!searchParams.has("quoteSource") && !searchParams.has("quoteId"))
      return;
    quoteParamsStripped.current = true;
    router.replace(chatPath);
  }, [chatPath, router, searchParams]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      void load(lastId);
    }, 4000);
    return () => window.clearInterval(timer);
  }, [load, lastId]);

  useEffect(() => {
    listRef.current?.scrollTo({
      top: listRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages.length]);

  function clearReplyContext() {
    setQuoteSource(null);
  }

  function onReplyToMessage(message: ChatMessage) {
    setQuoteSource({
      type: "chat_message",
      id: message.id,
      label: message.sender_email || "chat message",
    });
  }

  function quoteSourceFields(): {
    quote_source_type?: ChatQuoteSourceType;
    quote_source_id?: string;
  } {
    if (!quoteSource) return {};
    return {
      quote_source_type: quoteSource.type,
      quote_source_id: quoteSource.id,
    };
  }

  async function onSend(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text) return;
    setPending(true);
    setSendError(null);
    try {
      const msg = await sendChatText(briefId, {
        body: text,
        ...quoteSourceFields(),
      });
      setMessages((prev) =>
        prev.some((m) => m.id === msg.id) ? prev : [...prev, msg],
      );
      setDraft("");
      clearReplyContext();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Send failed.");
    } finally {
      setPending(false);
    }
  }

  async function onAttach(kind: "image" | "file", file: File | null) {
    if (!file) return;
    setPending(true);
    setSendError(null);
    try {
      const msg = await sendChatAttachment(briefId, {
        kind,
        file,
        ...quoteSourceFields(),
      });
      setMessages((prev) =>
        prev.some((m) => m.id === msg.id) ? prev : [...prev, msg],
      );
      clearReplyContext();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Upload failed.");
    } finally {
      setPending(false);
    }
  }

  async function onSendLocation(input: {
    lat: number;
    lng: number;
    label: string;
  }) {
    setPending(true);
    setSendError(null);
    try {
      const label = input.label.trim() || "Pinned location";
      const msg = await sendChatText(briefId, {
        kind: "location",
        lat: input.lat,
        lng: input.lng,
        location_label: label,
        body: label,
        ...quoteSourceFields(),
      });
      setMessages((prev) =>
        prev.some((m) => m.id === msg.id) ? prev : [...prev, msg],
      );
      clearReplyContext();
      setLocationOpen(false);
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Could not send location.");
      throw err;
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col">
      <PublicHeader />
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col px-4 pb-4 pt-6 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link
            href={backHref}
            className="inline-flex items-center rounded border border-[var(--accent)] px-3.5 py-1.5 font-[family-name:var(--font-sans)] text-sm text-[var(--accent)]"
          >
            ← Back
          </Link>
          <h1 className="font-[family-name:var(--font-display)] text-2xl text-[var(--foreground)]">
            Brief chat
          </h1>
        </div>
        <p className="mt-2 font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
          Private thread with your{" "}
          {role === "scout" ? "client" : "assigned scout"}. Voice calls stay off
          this page.
        </p>

        {error ? (
          <p
            role="alert"
            className="mt-4 font-[family-name:var(--font-sans)] text-sm text-red-700"
          >
            {error}
          </p>
        ) : null}

        <ul
          ref={listRef}
          className="mt-6 flex min-h-[50vh] flex-1 flex-col gap-3 overflow-y-auto rounded-2xl border border-[color-mix(in_srgb,var(--accent)_14%,transparent)] bg-[color-mix(in_srgb,var(--background)_88%,white)] p-4"
        >
          {messages.length === 0 && !error ? (
            <li className="m-auto text-center font-[family-name:var(--font-sans)] text-sm text-[var(--muted)]">
              {!loaded
                ? "Loading messages…"
                : waitingForScout
                  ? "Chat opens when a scout is assigned to this brief."
                  : "No messages yet. Say hello."}
            </li>
          ) : null}
          {messages.map((m) => (
            <MessageBubble
              key={m.id}
              message={m}
              mine={!!me && m.sender === me.id}
              briefId={briefId}
              onReply={onReplyToMessage}
            />
          ))}
        </ul>

        {replyBanner ? (
          <div className="mt-3 flex items-start justify-between gap-3 rounded-lg border border-[var(--accent)]/30 bg-[var(--accent)]/8 px-3 py-2 font-[family-name:var(--font-sans)] text-sm">
            <div className="min-w-0">
              <p className="text-xs text-[var(--muted)]">
                Quoting {replyBanner.from}
              </p>
              <p className="truncate">{replyBanner.body}</p>
            </div>
            <button
              type="button"
              onClick={clearReplyContext}
              className="text-[var(--muted)]"
            >
              ✕
            </button>
          </div>
        ) : null}

        <form
          onSubmit={(e) => void onSend(e)}
          className="mt-3 space-y-2 font-[family-name:var(--font-sans)]"
        >
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => imageInputRef.current?.click()}
              disabled={waitingForScout}
              className="rounded border border-[var(--muted)]/30 px-2.5 py-2 text-sm disabled:opacity-60"
            >
              Photo
            </button>
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              disabled={waitingForScout}
              className="rounded border border-[var(--muted)]/30 px-2.5 py-2 text-sm disabled:opacity-60"
            >
              File
            </button>
            <button
              type="button"
              onClick={() => setLocationOpen(true)}
              disabled={pending || waitingForScout}
              className="rounded border border-[var(--muted)]/30 px-2.5 py-2 text-sm disabled:opacity-60"
            >
              Location
            </button>
          </div>
          <input
            ref={imageInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0] ?? null;
              e.target.value = "";
              void onAttach("image", file);
            }}
          />
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,.doc,.docx,.xls,.xlsx,.txt,application/pdf,text/plain"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0] ?? null;
              e.target.value = "";
              void onAttach("file", file);
            }}
          />
          <div className="flex gap-2">
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder="Type a message"
              disabled={waitingForScout}
              className="min-w-0 flex-1 rounded-xl border border-[color-mix(in_srgb,var(--accent)_22%,transparent)] bg-white/70 px-3.5 py-2.5 text-sm outline-none focus:border-[var(--accent)]"
            />
            <button
              type="submit"
              disabled={pending || waitingForScout || !draft.trim()}
              className="rounded-xl bg-[var(--accent)] px-4 py-2.5 text-sm text-white disabled:opacity-60"
            >
              Send
            </button>
          </div>
        </form>
      </main>
      <ChatLocationPicker
        open={locationOpen}
        pending={pending}
        onClose={() => setLocationOpen(false)}
        onSend={onSendLocation}
      />
    </div>
  );
}

export function BriefChatPage({
  role,
  briefId,
}: {
  role: "seeker" | "student" | "scout";
  briefId: string;
}) {
  return (
    <RequireAuth allowedRoles={[role]}>
      <ChatBody role={role} briefId={briefId} />
    </RequireAuth>
  );
}
