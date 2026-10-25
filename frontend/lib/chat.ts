import { apiUrl } from "@/lib/api";
import { formatApiError, getAccessToken } from "@/lib/auth";

export type ChatMessageKind = "text" | "image" | "file" | "location";

export type ChatReplyPreview = {
  id: string;
  body: string;
  sender_email: string | null;
  kind: ChatMessageKind;
};

export type ChatMessage = {
  id: string;
  kind: ChatMessageKind;
  body: string;
  sender: string;
  sender_email: string;
  reply_to: ChatReplyPreview | null;
  has_attachment: boolean;
  lat: string | null;
  lng: string | null;
  location_label: string;
  created_at: string;
};

type ApiErrorBody = {
  detail?: string | string[];
  non_field_errors?: string[];
  [key: string]: unknown;
};

async function parseJson(res: Response): Promise<ApiErrorBody | null> {
  try {
    return (await res.json()) as ApiErrorBody;
  } catch {
    return null;
  }
}

function authHeaders(json = true): HeadersInit {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated.");
  const headers: Record<string, string> = {
    Authorization: `Bearer ${token}`,
  };
  if (json) headers["Content-Type"] = "application/json";
  return headers;
}

export async function fetchBriefChat(
  briefId: string,
  after?: string | null,
): Promise<ChatMessage[]> {
  const q = after ? `?after=${encodeURIComponent(after)}` : "";
  const res = await fetch(apiUrl(`/api/v1/briefs/${briefId}/chat/${q}`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load chat."));
  }
  return body as unknown as ChatMessage[];
}

export async function sendChatText(
  briefId: string,
  input: {
    body: string;
    reply_to?: string | null;
    quote_body?: string | null;
    quote_from?: string | null;
    kind?: "text" | "location";
    lat?: string | number | null;
    lng?: string | number | null;
    location_label?: string;
  },
): Promise<ChatMessage> {
  const res = await fetch(apiUrl(`/api/v1/briefs/${briefId}/chat/`), {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not send message."));
  }
  return body as unknown as ChatMessage;
}

export async function sendChatAttachment(
  briefId: string,
  input: {
    kind: "image" | "file";
    file: File;
    body?: string;
    reply_to?: string | null;
    quote_body?: string | null;
    quote_from?: string | null;
  },
): Promise<ChatMessage> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated.");
  const form = new FormData();
  form.append("kind", input.kind);
  form.append("file", input.file);
  if (input.body) form.append("body", input.body);
  if (input.reply_to) form.append("reply_to", input.reply_to);
  if (input.quote_body) form.append("quote_body", input.quote_body);
  if (input.quote_from) form.append("quote_from", input.quote_from);
  const res = await fetch(apiUrl(`/api/v1/briefs/${briefId}/chat/`), {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: form,
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not upload attachment."));
  }
  return body as unknown as ChatMessage;
}

export function chatFileUrl(briefId: string, messageId: string): string {
  return apiUrl(`/api/v1/briefs/${briefId}/chat/files/${messageId}/`);
}

export async function downloadChatFile(
  briefId: string,
  messageId: string,
  filename: string,
): Promise<void> {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated.");
  const res = await fetch(chatFileUrl(briefId, messageId), {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) {
    throw new Error("Could not download file.");
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename || "attachment";
  a.click();
  URL.revokeObjectURL(url);
}
