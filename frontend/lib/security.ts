import { apiUrl } from "@/lib/api";
import { csrfHeaders, formatApiError, getAccessToken } from "@/lib/auth";

export type LoginCapEntry = {
  key_prefix: string;
  first_seen: string;
  last_seen: string;
  count: number;
  backoff_s: number;
  window_ends_at: string;
  registered: boolean;
  expires_at: string;
};

export type LoginCapLookup = { key_prefix: string; at_cap: boolean };

type ApiErrorBody = Record<string, unknown>;

async function parseJson(res: Response): Promise<ApiErrorBody | null> {
  try {
    return (await res.json()) as ApiErrorBody;
  } catch {
    return null;
  }
}

function authHeaders(): HeadersInit {
  if (!getAccessToken()) throw new Error("Not authenticated.");
  return csrfHeaders();
}

export async function listLoginCaps(): Promise<LoginCapEntry[]> {
  const res = await fetch(apiUrl("/api/v1/admin/security/login-caps/"), {
    headers: authHeaders(),
    cache: "no-store",
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load login lockouts."));
  }
  const results = (body as { results?: LoginCapEntry[] } | null)?.results;
  return Array.isArray(results) ? results : [];
}

export async function lookupLoginCap(email: string): Promise<LoginCapLookup> {
  const res = await fetch(
    apiUrl("/api/v1/admin/security/login-caps/lookup/"),
    {
      method: "POST",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
      cache: "no-store",
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not look up that account."));
  }
  return body as unknown as LoginCapLookup;
}
