import { apiUrl } from "@/lib/api";
import { csrfHeaders, formatApiError, getAccessToken } from "@/lib/auth";

export type ScoutStage =
  | "brief"
  | "scouting"
  | "viewings"
  | "negotiation"
  | "documentation"
  | "completed";

export const SCOUT_STAGES: { id: ScoutStage; label: string }[] = [
  { id: "brief", label: "Housing brief" },
  { id: "scouting", label: "Scouting" },
  { id: "viewings", label: "Viewings" },
  { id: "negotiation", label: "Negotiation" },
  { id: "documentation", label: "Documentation" },
  { id: "completed", label: "Completed" },
];

export function stageLabel(stage: ScoutStage): string {
  return SCOUT_STAGES.find((entry) => entry.id === stage)?.label ?? stage;
}

export const PROMISE_BANNER =
  "You will never be asked to pay before a verified, accompanied viewing.";

/** Scout/admin reminder — not client-facing “you won’t be charged” copy. */
export const SCOUT_PROMISE_BANNER =
  "Our promise to every scout-assisted client: you will never be asked to pay before a verified, accompanied viewing.";

export type ScoutStageLog = {
  id: string;
  stage: ScoutStage;
  notes: string;
  updated_by: string | null;
  updated_by_email: string | null;
  created_at: string;
};

export type LinkedListing = {
  title: string;
  cover_url: string | null;
};

export type ViewingStatus =
  | "scheduled"
  | "attended"
  | "completed"
  | "cancelled";

export const VIEWING_LABELS: Record<ViewingStatus, string> = {
  scheduled: "Booked",
  attended: "Attended, waiting for the client",
  completed: "Completed",
  cancelled: "Cancelled",
};

export type ViewingRecord = {
  id: string;
  listing_id: string | null;
  status: ViewingStatus;
  scheduled_for: string | null;
  attended_at: string | null;
  completed_at: string | null;
  client_confirmed_at: string | null;
  staff_override_at: string | null;
  evidence_note: string;
  created_at: string;
};

export type ScoutBrief = {
  id: string;
  client: string;
  client_email: string;
  assigned_scout: string | null;
  assigned_scout_email: string | null;
  budget_min_ksh: number;
  budget_max_ksh: number;
  preferred_areas: string;
  must_haves: Record<string, unknown>;
  move_in_date: string | null;
  current_stage: ScoutStage;
  payment_allowed: boolean;
  linked_listing?: LinkedListing | null;
  stage_logs: ScoutStageLog[];
  viewings?: ViewingRecord[];
  created_at: string;
  updated_at: string;
};

export type AdminScoutBrief = ScoutBrief & {
  service_fee_quoted_ksh: number | null;
  service_fee_paid: boolean;
  lease_confirmed: boolean;
  commission_amount_ksh: number | null;
  commission_paid: boolean;
};

export type ScoutUser = { id: string; email: string };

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
  const headers: Record<string, string> = { ...csrfHeaders() };
  if (json) headers["Content-Type"] = "application/json";
  return headers;
}

export async function listSeekerBriefs(): Promise<ScoutBrief[]> {
  const res = await fetch(apiUrl(`/api/v1/seeker/briefs/`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load briefs."));
  }
  return body as unknown as ScoutBrief[];
}

export async function getSeekerBrief(id: string): Promise<ScoutBrief> {
  const res = await fetch(apiUrl(`/api/v1/seeker/briefs/${id}/`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load brief."));
  }
  return body as unknown as ScoutBrief;
}

export async function createSeekerBrief(input: {
  budget_min_ksh: number;
  budget_max_ksh: number;
  preferred_areas: string;
  must_haves?: Record<string, unknown>;
  move_in_date?: string | null;
}): Promise<ScoutBrief> {
  const res = await fetch(apiUrl(`/api/v1/seeker/briefs/`), {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not submit brief."));
  }
  return body as unknown as ScoutBrief;
}

export async function listScoutBriefs(
  stage?: ScoutStage,
): Promise<ScoutBrief[]> {
  const qs = stage ? `?stage=${encodeURIComponent(stage)}` : "";
  const res = await fetch(apiUrl(`/api/v1/scout/briefs/${qs}`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load assigned briefs."));
  }
  return body as unknown as ScoutBrief[];
}

export async function updateScoutBriefStage(
  id: string,
  input: {
    stage: ScoutStage;
    notes?: string;
    guardian_update?: GuardianUpdateCode;
  },
): Promise<ScoutBrief> {
  const res = await fetch(apiUrl(`/api/v1/scout/briefs/${id}/stage/`), {
    method: "PATCH",
    headers: authHeaders(),
    body: JSON.stringify(input),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not update stage."));
  }
  return body as unknown as ScoutBrief;
}

export async function listAdminBriefs(): Promise<AdminScoutBrief[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/briefs/`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load briefs."));
  }
  return body as unknown as AdminScoutBrief[];
}

export async function listUnassignedBriefs(): Promise<ScoutBrief[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/briefs/unassigned/`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load unassigned briefs."));
  }
  return body as unknown as ScoutBrief[];
}

export async function listAdminScouts(): Promise<ScoutUser[]> {
  const res = await fetch(apiUrl(`/api/v1/admin/briefs/scouts/`), {
    headers: authHeaders(false),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load scouts."));
  }
  return body as unknown as ScoutUser[];
}

export async function assignScout(
  briefId: string,
  scoutId: string,
): Promise<ScoutBrief> {
  const res = await fetch(
    apiUrl(`/api/v1/admin/briefs/${briefId}/assign-scout/`),
    {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ scout_id: scoutId }),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not assign scout."));
  }
  return body as unknown as ScoutBrief;
}

async function postAdminFinance(
  briefId: string,
  actionPath: string,
  payload: Record<string, unknown>,
): Promise<AdminScoutBrief> {
  const res = await fetch(
    apiUrl(`/api/v1/admin/briefs/${briefId}/finance/${actionPath}/`),
    {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(payload),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not update finance record."));
  }
  return body as unknown as AdminScoutBrief;
}

export async function quoteServiceFee(
  briefId: string,
  amount: number,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "quote-service-fee", { amount, reason });
}

export async function markServiceFeePaid(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "mark-service-fee-paid", { reason });
}

export async function reverseServiceFeePaid(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "reverse-service-fee-paid", { reason });
}

export async function confirmLease(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "confirm-lease", { reason });
}

export async function reverseLease(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "reverse-lease", { reason });
}

export async function setCommissionAmount(
  briefId: string,
  amount: number,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "set-commission-amount", { amount, reason });
}

export async function clearCommissionAmount(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "clear-commission-amount", { reason });
}

export async function markCommissionPaid(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "mark-commission-paid", { reason });
}

export async function reverseCommissionPaid(
  briefId: string,
  reason: string,
): Promise<AdminScoutBrief> {
  return postAdminFinance(briefId, "reverse-commission-paid", { reason });
}

export async function scheduleViewing(
  briefId: string,
  input: { listing_id: string; scheduled_for: string },
): Promise<{ id: string; status: ViewingStatus }> {
  const res = await fetch(
    apiUrl(`/api/v1/scout/briefs/${briefId}/viewings/`),
    {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify(input),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not schedule viewing."));
  }
  return body as unknown as { id: string; status: ViewingStatus };
}

export async function attendViewing(
  briefId: string,
  viewingId: string,
  evidenceNote: string,
): Promise<{ id: string; status: ViewingStatus }> {
  const res = await fetch(
    apiUrl(`/api/v1/scout/briefs/${briefId}/viewings/${viewingId}/attend/`),
    {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ evidence_note: evidenceNote }),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not record attendance."));
  }
  return body as unknown as { id: string; status: ViewingStatus };
}

export async function confirmViewing(
  briefId: string,
  viewingId: string,
): Promise<{ id: string; status: ViewingStatus; confirmed: boolean }> {
  const res = await fetch(
    apiUrl(`/api/v1/seeker/briefs/${briefId}/viewings/${viewingId}/confirm/`),
    {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({}),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not confirm viewing."));
  }
  return body as unknown as {
    id: string;
    status: ViewingStatus;
    confirmed: boolean;
  };
}

export async function overrideCompleteViewing(
  briefId: string,
  viewingId: string,
  reason: string,
): Promise<{ id: string; status: ViewingStatus }> {
  const res = await fetch(
    apiUrl(
      `/api/v1/admin/briefs/${briefId}/viewings/${viewingId}/override-complete/`,
    ),
    {
      method: "POST",
      headers: authHeaders(),
      body: JSON.stringify({ reason }),
    },
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not override viewing."));
  }
  return body as unknown as { id: string; status: ViewingStatus };
}

export type BriefShareLink = {
  token: string;
  url: string;
  expires_at: string;
};

export type PublicBriefShare = {
  current_stage: ScoutStage;
  budget_min_ksh: number;
  budget_max_ksh: number;
  preferred_areas: string;
  must_haves: Record<string, unknown>;
  move_in_date: string | null;
  linked_listing?: LinkedListing | null;
  scout: { display_name: string | null; photo_url: string | null };
  guardian_update: string;
  guardian_update_text: string;
  expires_at: string | null;
};

/** Fixed enum codes for public guardian updates (ADR-008). */
export type GuardianUpdateCode =
  | "search_started"
  | "homes_shortlisted"
  | "viewing_scheduled"
  | "viewing_completed"
  | "negotiation_in_progress"
  | "documentation_in_progress"
  | "search_completed";

export const GUARDIAN_UPDATE_OPTIONS: {
  id: GuardianUpdateCode;
  label: string;
}[] = [
  { id: "search_started", label: "Search started" },
  { id: "homes_shortlisted", label: "Homes shortlisted" },
  { id: "viewing_scheduled", label: "Viewing scheduled" },
  { id: "viewing_completed", label: "Viewing completed" },
  { id: "negotiation_in_progress", label: "Negotiation in progress" },
  { id: "documentation_in_progress", label: "Documentation in progress" },
  { id: "search_completed", label: "Search completed" },
];

export async function createOrRotateBriefShare(
  briefId: string,
): Promise<BriefShareLink> {
  const res = await fetch(apiUrl(`/api/v1/seeker/briefs/${briefId}/share/`), {
    method: "POST",
    headers: authHeaders(),
    body: "{}",
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not create share link."));
  }
  return body as unknown as BriefShareLink;
}

export async function revokeBriefShare(briefId: string): Promise<void> {
  const res = await fetch(apiUrl(`/api/v1/seeker/briefs/${briefId}/share/`), {
    method: "DELETE",
    headers: authHeaders(false),
  });
  if (!res.ok) {
    const body = await parseJson(res);
    throw new Error(formatApiError(body, "Could not revoke share link."));
  }
}

export async function fetchPublicBriefShare(
  token: string,
): Promise<PublicBriefShare> {
  const res = await fetch(
    apiUrl(`/api/v1/public/brief-share/${encodeURIComponent(token)}/`),
  );
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Share link not found or expired."));
  }
  return body as unknown as PublicBriefShare;
}
