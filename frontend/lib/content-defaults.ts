import type { LegalSection, UtilityOption } from "@/lib/content";

export const DEFAULT_UTILITIES: UtilityOption[] = [
  { key: "wifi", label: "Wi‑Fi", sort_order: 10 },
  { key: "water", label: "Water", sort_order: 20 },
  { key: "power", label: "Power", sort_order: 30 },
  { key: "garbage", label: "Garbage", sort_order: 40 },
];

export const COPY = {
  landingHeadline: "Find a home near campus, or anywhere in town.",
  landingSubtitle:
    "Browse rooms and houses from verified posters. Students start from their university. Everyone else starts from the area.",
  studentTitle: "I'm a student",
  studentBody:
    "Hostels, bedsitters, and rooms near your university, from verified posters.",
  homeTitle: "I'm looking for a home",
  homeBody: "Houses and rooms across Nairobi and Kiambu, filtered to your budget.",
  verifiedLine: "Every listing comes from a verified poster.",
  generalTitle: "General browse",
  generalSubtitle: "Search by location, then refine with budget and amenities.",
  studentPageTitle: "Student housing",
  studentPageSubtitle: "Pick a university, then filter by distance and budget.",
  selfServePromise:
    "Every listing comes from a verified poster. If anyone asks you for money before a viewing, that breaks our rules. Report it in one tap.",
  scoutPromise:
    "Our promise to every scout-assisted client: you will never be asked to pay before a verified, accompanied viewing.",
  promiseBanner:
    "You will never be asked to pay before a verified, accompanied viewing.",
  termsTitle: "Terms of use",
  termsIntro:
    "Nestfind helps seekers find housing from verified posters, and optionally through a scout-assisted path. By using Nestfind you agree to use the platform honestly and not to solicit payment before a viewing.",
  paymentsBody:
    "Scout service fees and landlord commissions may be recorded manually by Nestfind ops. Automated M-Pesa STK is not part of v1. Tenants are never charged a platform commission.",
  privacyTitle: "Privacy",
  privacyIntro:
    "Nestfind uses the information needed to run listings, verification, and scout assistance. This page describes the current product controls; it is not a substitute for legal advice.",
  storeAccount:
    "Account identity, role, email, phone, session cookies, and password-reset records.",
  storeListing:
    "Listing content and media, including an approximate public pin and a protected exact pin.",
  storeBriefs:
    "Housing briefs, private scout chat messages/attachments, viewing records, and stage history.",
  storeIdentity:
    "Poster identity documents for verification — stored in a private vault and reviewed only by Nestfind admins. A submitted face photo is used for manual comparison with the ID; Nestfind does not use live capture, facial recognition, or a biometric vendor in v1.",
  storeReports:
    "Reports, moderation decisions, and the minimum audit events needed to operate the service.",
  sharingBody:
    "Public listing pages do not show poster or caretaker contact. A staff-issued, revocable grant with an expiry controls both contact and an exact pin for the authorised viewing party. Parent/guardian links are hashed capabilities and expose only a narrow read-only brief summary — never IDs, emails, chat, or payment fields. Nestfind may use OpenStreetMap only for already-coarsened public listing pins; we do not send private chat or exact viewing coordinates to a map provider.",
  cookiesBody:
    "Essential session cookies keep you signed in and protect account actions. They stay on whether you accept or reject the cookie banner. Analytics cookies, used to understand how the site is used, load only if you choose Accept. Your choice is stored in this browser; clear site data to see the banner again.",
  disclaimerTitle: "Verification disclaimer",
  disclaimerIntro:
    "Nestfind verifies poster identity documents before listings go live. A Verified Poster badge means we reviewed ID materials — it is not a guarantee of property condition, landlord behaviour, or lease outcome. It also does not mean Nestfind performed a live-capture or liveness check.",
  coversId: "Manual poster ID and submitted face-photo comparison in Nestfind admin.",
  coversStudent: "Optional student verification pathways where applicable.",
  coversModeration: "Admin moderation of listings before publish.",
  responsibilityBody:
    "Always attend a viewing before paying rent or deposits. Use the one-tap report control if someone asks for money before a viewing or if a listing looks fake. Nestfind may resolve reports and take listing action; we do not replace police or legal advice.",
} as const;

function section(
  id: string,
  page: LegalSection["page"],
  headingKey: string,
  heading: string,
  sortOrder: number,
  paragraphs: Array<[string, string, "paragraph" | "list"]>,
): LegalSection {
  return {
    id,
    page,
    heading_key: headingKey,
    heading,
    heading_locked: false,
    heading_max_length: 300,
    sort_order: sortOrder,
    removable: false,
    paragraphs: paragraphs.map(([key, text, style], index) => ({
      key,
      text,
      locked: false,
      max_length: 4000,
      style,
      sort_order: index,
    })),
  };
}

export const TERMS_SECTIONS: LegalSection[] = [
  section("terms-self-serve", "terms", "terms.self_serve.heading", "Self-serve browsing", 10, [
    ["shared.self_serve_promise", COPY.selfServePromise, "paragraph"],
  ]),
  section("terms-scout", "terms", "terms.scout.heading", "Scout-assisted housing", 20, [
    ["shared.scout_promise_banner", COPY.scoutPromise, "paragraph"],
    ["shared.promise_banner", COPY.promiseBanner, "paragraph"],
  ]),
  section("terms-payments", "terms", "terms.payments.heading", "Payments in v1", 30, [
    ["terms.payments.body", COPY.paymentsBody, "paragraph"],
  ]),
];

export const PRIVACY_SECTIONS: LegalSection[] = [
  section("privacy-store", "privacy", "privacy.store.heading", "What we store", 10, [
    ["privacy.store.account", COPY.storeAccount, "list"],
    ["privacy.store.listing", COPY.storeListing, "list"],
    ["privacy.store.briefs", COPY.storeBriefs, "list"],
    ["privacy.store.identity", COPY.storeIdentity, "list"],
    ["privacy.store.reports", COPY.storeReports, "list"],
  ]),
  section("privacy-sharing", "privacy", "privacy.sharing.heading", "Sharing", 20, [
    ["privacy.sharing.body", COPY.sharingBody, "paragraph"],
  ]),
  section("privacy-cookies", "privacy", "privacy.cookies.heading", "Cookies", 40, [
    ["privacy.cookies.body", COPY.cookiesBody, "paragraph"],
  ]),
];

export const DISCLAIMER_SECTIONS: LegalSection[] = [
  section(
    "disclaimer-covers",
    "disclaimer",
    "disclaimer.covers.heading",
    "What verification covers",
    10,
    [
      ["disclaimer.covers.id", COPY.coversId, "list"],
      ["disclaimer.covers.student", COPY.coversStudent, "list"],
      ["disclaimer.covers.moderation", COPY.coversModeration, "list"],
    ],
  ),
  section("disclaimer-promises", "disclaimer", "disclaimer.promises.heading", "Our promises", 20, [
    ["shared.self_serve_promise", COPY.selfServePromise, "paragraph"],
    ["shared.scout_promise_banner", COPY.scoutPromise, "paragraph"],
  ]),
  section(
    "disclaimer-responsibility",
    "disclaimer",
    "disclaimer.responsibility.heading",
    "Your responsibility",
    30,
    [["disclaimer.responsibility.body", COPY.responsibilityBody, "paragraph"]],
  ),
];
