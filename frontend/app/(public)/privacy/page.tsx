import { PrivacyDocument } from "@/app/(public)/_components/LegalDocument";

/**
 * Privacy support mailbox must be an explicit build/runtime configuration
 * (PR-9.25 / NF-SEC-046). Never invent a placeholder address.
 */
const privacySupportEmail = (
  process.env.NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL ?? ""
).trim();

if (!privacySupportEmail && process.env.NODE_ENV === "production") {
  throw new Error(
    "NEXT_PUBLIC_PRIVACY_SUPPORT_EMAIL must be set for production builds.",
  );
}

export default function PrivacyPage() {
  return <PrivacyDocument email={privacySupportEmail} />;
}
