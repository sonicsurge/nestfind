import { apiUrl } from "@/lib/api";
import { csrfHeaders, formatApiError, getAccessToken } from "@/lib/auth";
import type { Listing } from "@/lib/listings";

export type BrowseMode = "student" | "general";

export type BrowseFilters = {
  mode?: BrowseMode;
  university_id?: string;
  location?: string;
  budget_min?: string;
  budget_max?: string;
  property_type?: string;
  bedrooms?: string;
  furnished?: string;
  utilities?: string[];
  verification_badge?: string;
  max_distance_km?: string;
  page?: string;
  page_size?: string;
};

export type BrowseResults = {
  count: number;
  page: number;
  page_size: number;
  results: Listing[];
};

export type ListingContact = {
  phone: string;
  email: string;
  caretaker_name?: string;
  caretaker_phone?: string;
};

export type ReportReason = "pay_before_viewing" | "fake_listing" | "other";
export type ReportStatus =
  "open" | "warned" | "taken_down" | "dismissed" | "restored";

export type ListingReport = {
  id: string;
  listing_id: string;
  listing_title?: string;
  reporter_id: string | null;
  reporter_email?: string;
  subject_erased?: boolean;
  reason: ReportReason;
  details: string;
  status: ReportStatus;
  resolved_by_id: string | null;
  created_at: string;
  prior_enforcement: Array<{
    action: "warned" | "taken_down";
    created_at: string;
  }>;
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

function authHeaders(): HeadersInit {
  const token = getAccessToken();
  if (!token) throw new Error("Not authenticated.");
  return csrfHeaders();
}

export function buildBrowseQuery(filters: BrowseFilters): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value == null || value === "") continue;
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item) params.append(key, item);
      }
    } else {
      params.set(key, value);
    }
  }
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export async function searchListings(
  filters: BrowseFilters,
): Promise<BrowseResults> {
  const res = await fetch(
    apiUrl(`/api/v1/listings/${buildBrowseQuery(filters)}`),
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not search listings."));
  }
  return body as unknown as BrowseResults;
}

export async function fetchPublicListing(id: string): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/listings/${id}/`));
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load listing."));
  }
  return body as unknown as Listing;
}

export async function fetchListingContact(id: string): Promise<ListingContact> {
  const res = await fetch(apiUrl(`/api/v1/listings/${id}/contact/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load contact."));
  }
  return body as unknown as ListingContact;
}

export async function reportListing(
  id: string,
  input: { reason: ReportReason; details?: string },
): Promise<ListingReport> {
  const res = await fetch(apiUrl(`/api/v1/listings/${id}/report/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not submit report."));
  }
  return body as unknown as ListingReport;
}

export async function listAdminReports(
  status?: ReportStatus,
): Promise<ListingReport[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(apiUrl(`/api/v1/admin/reports/${qs}`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load reports."));
  }
  if (Array.isArray(body)) return body as unknown as ListingReport[];
  const results = (body as { results?: ListingReport[] } | null)?.results;
  return Array.isArray(results) ? results : [];
}

export async function resolveAdminReport(
  reportId: string,
  status: Exclude<ReportStatus, "open">,
  reason: string,
): Promise<ListingReport> {
  const res = await fetch(
    apiUrl(`/api/v1/admin/reports/${reportId}/resolve/`),
    {
      method: "POST",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ status, reason }),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not resolve report."));
  }
  return body as unknown as ListingReport;
}

export const SELF_SERVE_PROMISE =
  "Every listing comes from a verified poster. If anyone asks you for money before a viewing, that breaks our rules. Report it in one tap.";
