/** History and logout behavior for every authenticated role. */

export const PROTECTED_ROLES = ["seeker", "student", "poster", "scout", "admin"];

export function protectedRestoreAction({ type, persisted = false, role = "seeker" } = {}) {
  if (!PROTECTED_ROLES.includes(role)) {
    return { conceal: true, revalidate: true, clearSession: true, navigate: "/", reason: "unknown-role" };
  }
  if (type === "logout") {
    return { conceal: true, revalidate: false, clearSession: true, navigate: "/", reason: "logout" };
  }
  if (type === "refresh-failed") {
    return {
      conceal: true,
      revalidate: false,
      clearSession: true,
      navigate: null,
      reason: "refresh-failed",
    };
  }
  if (type === "pageshow" && persisted) {
    return { conceal: true, revalidate: true, clearSession: true, navigate: null, reason: "bfcache" };
  }
  if (type === "popstate") {
    return { conceal: true, revalidate: true, clearSession: false, navigate: null, reason: "history" };
  }
  return { conceal: false, revalidate: false, clearSession: false, navigate: null, reason: "visible" };
}

/**
 * Exact coordinates and other grant-only listing fields may be applied only
 * after `/auth/me/` has succeeded. Otherwise keep the public projection.
 */
export function listingProjectionForSession(listing, sessionConfirmed) {
  if (!listing || sessionConfirmed || listing.pin_precision !== "exact") return listing;
  return { ...listing, lat: null, lng: null, pin_precision: "none" };
}
