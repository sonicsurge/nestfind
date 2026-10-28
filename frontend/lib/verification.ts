import { apiUrl } from "@/lib/api";
import { csrfHeaders, formatApiError, getAccessToken } from "@/lib/auth";

export type VerificationStatusPayload = {
  application_id: string | null;
  status: "pending" | "approved" | "rejected" | null;
  notes: string;
  has_approval_letter: boolean;
  reviewed_at: string | null;
  created_at: string | null;
  is_verified_poster: boolean;
  is_student_verified: boolean;
  can_reapply: boolean;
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

export async function fetchVerificationStatus(): Promise<VerificationStatusPayload> {
  const res = await fetch(apiUrl(`/api/v1/poster/verification/status/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load verification status."));
  }
  return body as unknown as VerificationStatusPayload;
}

export async function applyVerification(input: {
  idFront: File;
  idBack: File;
  selfie: File;
  approvalLetter?: File | null;
}): Promise<{ id: string; status: string; has_approval_letter: boolean }> {
  const fd = new FormData();
  fd.append("id_front", input.idFront);
  fd.append("id_back", input.idBack);
  fd.append("selfie", input.selfie);
  if (input.approvalLetter) {
    fd.append("approval_letter", input.approvalLetter);
  }
  const res = await fetch(apiUrl(`/api/v1/poster/verification/apply/`), {
    method: "POST",
    headers: authHeaders(),
    body: fd,
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not submit verification."));
  }
  return body as unknown as {
    id: string;
    status: string;
    has_approval_letter: boolean;
  };
}

export type AdminVerificationApplication = {
  id: string;
  poster_email: string;
  status: "pending" | "approved" | "rejected";
  has_approval_letter: boolean;
  has_id_front: boolean;
  has_id_back: boolean;
  has_selfie: boolean;
  notes?: string;
  reviewed_by_email?: string | null;
  reviewed_at?: string | null;
  assurance_level?: "manual_submitted_photo";
  reviewer_attestation?: VerificationAttestation;
  attested_at?: string | null;
  created_at: string;
  updated_at: string;
};

export type VerificationVaultField =
  | "id_front"
  | "id_back"
  | "selfie"
  | "approval_letter";

export type VerificationAttestation = {
  id_front_reviewed: boolean;
  id_back_reviewed: boolean;
  submitted_photo_compared: boolean;
  identity_consistent: boolean;
};

export async function listPendingVerifications(): Promise<
  AdminVerificationApplication[]
> {
  const res = await fetch(apiUrl(`/api/v1/admin/verification/pending/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load verification queue."));
  }
  return body as unknown as AdminVerificationApplication[];
}

export async function getAdminVerification(
  id: string,
): Promise<AdminVerificationApplication> {
  const res = await fetch(apiUrl(`/api/v1/admin/verification/${id}/`), {
    headers: authHeaders(),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not load application."));
  }
  return body as unknown as AdminVerificationApplication;
}

export async function fetchVerificationFileBlob(
  id: string,
  field: VerificationVaultField,
): Promise<Blob> {
  const res = await fetch(
    apiUrl(`/api/v1/admin/verification/${id}/files/${field}/`),
    { headers: authHeaders() },
  );
  if (!res.ok) {
    throw new Error("Could not load document.");
  }
  return res.blob();
}

export async function approveVerification(
  id: string,
  attestation: VerificationAttestation,
): Promise<AdminVerificationApplication> {
  const res = await fetch(apiUrl(`/api/v1/admin/verification/${id}/approve/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ attestation }),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not approve application."));
  }
  return body as unknown as AdminVerificationApplication;
}

export async function rejectVerification(
  id: string,
  notes: string,
): Promise<AdminVerificationApplication> {
  const res = await fetch(apiUrl(`/api/v1/admin/verification/${id}/reject/`), {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ notes }),
  });
  const body = await parseJson(res);
  if (!res.ok) {
    throw new Error(formatApiError(body, "Could not reject application."));
  }
  return body as unknown as AdminVerificationApplication;
}
