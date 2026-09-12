import { formatApiError, getAccessToken } from "@/lib/auth";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000";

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
  return { Authorization: `Bearer ${token}` };
}

export async function fetchVerificationStatus(): Promise<VerificationStatusPayload> {
  const res = await fetch(`${API_BASE}/api/v1/poster/verification/status/`, {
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
  const res = await fetch(`${API_BASE}/api/v1/poster/verification/apply/`, {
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
