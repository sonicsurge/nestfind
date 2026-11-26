import { apiUrl } from "@/lib/api";
import { csrfHeaders, formatApiError } from "@/lib/auth";

export type CopyBlock = {
  key: string;
  text: string;
  locked: boolean;
  max_length: number;
};

export type LegalParagraph = {
  key: string;
  text: string;
  locked: boolean;
  max_length: number;
  style: "paragraph" | "list";
  sort_order: number;
};

export type LegalSection = {
  id: string;
  page: "terms" | "privacy" | "disclaimer";
  heading_key: string;
  heading: string;
  heading_locked: boolean;
  heading_max_length: number;
  sort_order: number;
  removable: boolean;
  paragraphs: LegalParagraph[];
};

export type UtilityOption = {
  key: string;
  label: string;
  sort_order: number;
};

export type PublicContent = {
  blocks: CopyBlock[];
  sections: LegalSection[];
  utilities: UtilityOption[];
};

type ApiErrorBody = {
  detail?: string | string[];
  non_field_errors?: string[];
  [key: string]: unknown;
};

let snapshot: PublicContent | null = null;
let inflight: Promise<PublicContent | null> | null = null;
const listeners = new Set<() => void>();

export function getContentSnapshot(): PublicContent | null {
  return snapshot;
}

export function subscribeContent(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function emit(): void {
  listeners.forEach((listener) => listener());
}

async function parseJson(res: Response): Promise<ApiErrorBody | null> {
  try {
    return (await res.json()) as ApiErrorBody;
  } catch {
    return null;
  }
}

export async function fetchContent(): Promise<PublicContent> {
  const res = await fetch(apiUrl("/api/v1/content/"));
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load page text."));
  }
  return body as unknown as PublicContent;
}

export function ensureContent(): Promise<PublicContent | null> {
  if (snapshot) return Promise.resolve(snapshot);
  if (!inflight) {
    inflight = fetchContent()
      .then((data) => {
        snapshot = data;
        emit();
        return data;
      })
      .catch(() => null)
      .finally(() => {
        inflight = null;
      });
  }
  return inflight;
}

export async function refreshContent(): Promise<void> {
  snapshot = await fetchContent();
  emit();
}

async function writeJson<T>(
  path: string,
  method: string,
  payload?: unknown,
): Promise<T> {
  const res = await fetch(apiUrl(path), {
    method,
    headers: { ...csrfHeaders(), "Content-Type": "application/json" },
    credentials: "same-origin",
    body: payload === undefined ? undefined : JSON.stringify(payload),
  });
  if (res.status === 204) return undefined as T;
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not save that change."));
  }
  return body as T;
}

export function patchCopy(key: string, text: string): Promise<CopyBlock> {
  return writeJson<CopyBlock>(`/api/v1/admin/content/${key}/`, "PATCH", { text });
}

export function createLegalSection(input: {
  page: LegalSection["page"];
  heading: string;
  body: string;
}): Promise<LegalSection> {
  return writeJson<LegalSection>("/api/v1/admin/content/sections/", "POST", input);
}

export function deleteLegalSection(id: string): Promise<void> {
  return writeJson<void>(`/api/v1/admin/content/sections/${id}/`, "DELETE");
}

export function createUtility(label: string): Promise<UtilityOption> {
  return writeJson<UtilityOption>("/api/v1/admin/utilities/", "POST", { label });
}

export function createPropertyType(name: string): Promise<{ id: string; name: string }> {
  return writeJson("/api/v1/admin/property-types/", "POST", { name });
}

export function createUniversity(input: {
  name: string;
  campus_lat?: string;
  campus_lng?: string;
}): Promise<{ id: string; name: string }> {
  return writeJson("/api/v1/admin/universities/", "POST", input);
}
