export const COOKIE_CONSENT_KEY = "nestfind_cookie_consent";

export type CookieConsent = "accepted" | "rejected";

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

/** Stored banner choice, or null when the visitor has not chosen yet. */
export function getCookieConsent(): CookieConsent | null {
  if (!isBrowser()) return null;
  try {
    const value = window.localStorage.getItem(COOKIE_CONSENT_KEY);
    if (value === "accepted" || value === "rejected") return value;
    return null;
  } catch {
    return null;
  }
}

export function setCookieConsent(choice: CookieConsent): void {
  if (!isBrowser()) return;
  window.localStorage.setItem(COOKIE_CONSENT_KEY, choice);
}

/**
 * Gate future analytics scripts on this. Essential session cookies are always
 * allowed and do not depend on this flag.
 */
export function hasAnalyticsConsent(): boolean {
  return getCookieConsent() === "accepted";
}
