import { apiUrl } from "@/lib/api";
import { csrfHeaders, formatApiError, getAccessToken } from "@/lib/auth";

export type PropertyType = {
  id: string;
  name: string;
  slug: string;
  is_system: boolean;
  status: "system" | "approved" | "pending" | "rejected";
  created_at: string;
};

export type University = {
  id: string;
  name: string;
  slug: string;
  campus_lat: string | null;
  campus_lng: string | null;
  logo_url: string;
  is_active: boolean;
  created_at: string;
};

export type ListingPhoto = {
  id: string;
  url: string;
  sort_order: number;
  uploaded_at: string;
};

export type ListingStatus =
  | "draft"
  | "pending_review"
  | "published"
  | "rejected"
  | "archived";

export type Listing = {
  id: string;
  poster_id: string;
  title: string;
  description: string;
  property_type: PropertyType;
  property_type_id: string;
  rent_ksh: number;
  deposit_ksh: number | null;
  advance_ksh: number | null;
  move_in_total: number;
  bedrooms: number;
  is_furnished: boolean;
  utilities: Record<string, boolean>;
  location_text: string;
  lat: string | null;
  lng: string | null;
  pin_precision?: "approximate" | "exact" | "none";
  caretaker_name?: string;
  caretaker_phone?: string;
  viewing_scheduled_at?: string | null;
  visibility: "general" | "student" | "both";
  university_id: string | null;
  verification_badge: string;
  student_eligible_override?: boolean;
  student_eligibility_reason?: string;
  student_eligibility_marked_at?: string | null;
  status: ListingStatus;
  rejection_reason: string;
  can_cancel_edit?: boolean;
  moderation_hold?: boolean;
  public_text_findings?: { field: string; category: string }[];
  /** Staff-only: number of open reports. Present only on admin queue responses. */
  open_report_count?: number;
  photos: ListingPhoto[];
  created_at: string;
  updated_at: string;
  published_at: string | null;
};

export type ListingContact = {
  phone: string;
  email: string;
  caretaker_name?: string;
  caretaker_phone?: string;
  access_expires_at?: string | null;
};

export type DisclosureSubject = {
  id: string;
  email: string;
  role: "seeker" | "student" | "scout";
};

export type DisclosureGrantParty = "seeker" | "scout";

export type DisclosureGrant = {
  id: string;
  party: DisclosureGrantParty;
  pair_id: string;
  seeker: string;
  seeker_email: string;
  assigned_scout: string;
  assigned_scout_email: string;
  issued_by: string;
  issued_by_email: string;
  scheduled_for: string;
  issued_at: string;
  expires_at: string;
  revoked_at: string | null;
  revoked_by: string | null;
  revoked_by_email: string | null;
  revocation_reason: string;
  active: boolean;
};

export type ModerationChecklist = {
  photos_match_description: boolean;
  rent_plausible: boolean;
  location_matches_area: boolean;
  visibility_correct: boolean;
};

export type ListingWriteInput = {
  title: string;
  description?: string;
  property_type_id?: string | null;
  custom_property_type_name?: string;
  rent_ksh: number;
  deposit_ksh?: number | null;
  advance_ksh?: number | null;
  bedrooms?: number;
  is_furnished?: boolean;
  utilities?: Record<string, boolean>;
  location_text: string;
  lat?: string | null;
  lng?: string | null;
  caretaker_name?: string;
  caretaker_phone?: string;
  viewing_scheduled_at?: string | null;
  status?: "published" | "archived" | "draft";
  visibility?: "general" | "student" | "both";
  university_id?: string | null;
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

export async function fetchUniversities(): Promise<University[]> {
  const res = await fetch(apiUrl(`/api/v1/universities/`));
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load universities."));
  }
  return body as unknown as University[];
}

export async function fetchPropertyTypes(): Promise<PropertyType[]> {
  const res = await fetch(apiUrl(`/api/v1/property-types/`));
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load property types."));
  }
  return body as unknown as PropertyType[];
}

/** System and approved types plus this poster's own pending names. */
export async function fetchPosterPropertyTypes(): Promise<PropertyType[]> {
  const res = await fetch(apiUrl(`/api/v1/poster/property-types/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load property types."));
  }
  return body as unknown as PropertyType[];
}

export async function listPendingPropertyTypes(): Promise<PropertyType[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/property-types/pending/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load pending property types."));
  }
  return body as unknown as PropertyType[];
}

export async function moderatePropertyType(
  id: string,
  action: "approve" | "reject",
): Promise<PropertyType> {
  const res = await fetch(
    apiUrl(`/api/v1/admin/property-types/${id}/${action}/`),
    { method: "POST", headers: authHeaders() },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not update property type."));
  }
  return body as unknown as PropertyType;
}

export function propertyTypeLabel(t: PropertyType): string {
  if (t.status === "pending") return `${t.name} (Pending review)`;
  return t.is_system ? t.name : `${t.name} (custom)`;
}

export async function fetchMyListings(): Promise<Listing[]> {
  const res = await fetch(apiUrl(`/api/v1/poster/listings/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load listings."));
  }
  return body as unknown as Listing[];
}

export async function fetchMyListing(id: string): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/poster/listings/${id}/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load listing."));
  }
  return body as unknown as Listing;
}

export async function createListing(input: ListingWriteInput): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/poster/listings/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not create listing."));
  }
  return body as unknown as Listing;
}

export async function updateListing(
  id: string,
  input: Partial<ListingWriteInput>,
): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/poster/listings/${id}/`), {
    method: "PATCH",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not update listing."));
  }
  return body as unknown as Listing;
}

export async function uploadListingPhoto(
  id: string,
  image: File,
): Promise<ListingPhoto> {
  const fd = new FormData();
  fd.append("image", image);
  const res = await fetch(apiUrl(`/api/v1/poster/listings/${id}/photos/`), {
    method: "POST",
    headers: authHeaders(),
    body: fd,
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not upload photo."));
  }
  return body as unknown as ListingPhoto;
}

export async function submitListing(id: string): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/poster/listings/${id}/submit/`), {
    method: "POST",
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not submit listing."));
  }
  return body as unknown as Listing;
}

export async function cancelListingEdit(id: string): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/poster/listings/${id}/cancel-edit/`), {
    method: "POST",
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not cancel edit."));
  }
  return body as unknown as Listing;
}

export async function listPendingListings(): Promise<Listing[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/pending/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load pending listings."));
  }
  return body as unknown as Listing[];
}

export async function getAdminListing(id: string): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/${id}/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load listing."));
  }
  return body as unknown as Listing;
}

export async function approveListing(
  id: string,
  input: {
    checklist: ModerationChecklist;
    override_reason?: string;
    student_eligible_override?: boolean;
    student_eligibility_reason?: string;
  },
): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/${id}/approve/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not approve listing."));
  }
  return body as unknown as Listing;
}

export async function fetchListingContact(id: string): Promise<ListingContact | null> {
  if (!getAccessToken()) return null;
  const res = await fetch(apiUrl(`/api/v1/listings/${id}/contact/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (res.status === 403 || res.status === 404) return null;
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load listing contact."));
  }
  return body as unknown as ListingContact;
}

export async function listDisclosureCandidates(query: string): Promise<Listing[]> {
  const res = await fetch(
    apiUrl(`/api/v1/admin/listings/published/?query=${encodeURIComponent(query)}`),
    { headers: authHeaders() },
  );
  const body = await parseJson(res);
  if (!res.ok) throw new Error(formatApiError(body, "Could not load listings."));
  return body as unknown as Listing[];
}

export async function searchDisclosureSubjects(
  query: string,
  role: "seeker" | "student" | "scout" | "recipient",
): Promise<DisclosureSubject[]> {
  const params = new URLSearchParams({ query, role });
  const res = await fetch(apiUrl(`/api/v1/admin/listings/disclosure-subjects/?${params}`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) throw new Error(formatApiError(body, "Could not find accounts."));
  return body as unknown as DisclosureSubject[];
}

export async function listDisclosureGrants(listingId: string): Promise<DisclosureGrant[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/${listingId}/disclosure-grants/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) throw new Error(formatApiError(body, "Could not load disclosure grants."));
  return body as unknown as DisclosureGrant[];
}

export async function issueDisclosureGrant(
  listingId: string,
  input: { seeker_id: string; assigned_scout_id: string; scheduled_for: string },
): Promise<DisclosureGrant[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/${listingId}/disclosure-grants/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) throw new Error(formatApiError(body, "Could not issue disclosure grant."));
  return body as unknown as DisclosureGrant[];
}

export async function revokeDisclosureGrant(
  listingId: string,
  grantId: string,
  reason: string,
): Promise<DisclosureGrant> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/${listingId}/disclosure-grants/${grantId}/revoke/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
  const body = await parseJson(res);
  if (!res.ok) throw new Error(formatApiError(body, "Could not revoke disclosure grant."));
  return body as unknown as DisclosureGrant;
}

export async function rejectListing(
  id: string,
  reason: string,
): Promise<Listing> {
  const res = await fetch(apiUrl(`/api/v1/admin/listings/${id}/reject/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ reason }),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not reject listing."));
  }
  return body as unknown as Listing;
}

export function statusLabel(status: ListingStatus): string {
  switch (status) {
    case "draft":
      return "Draft";
    case "pending_review":
      return "Pending review";
    case "published":
      return "Published";
    case "rejected":
      return "Rejected";
    case "archived":
      return "Offline";
    default:
      return status;
  }
}
