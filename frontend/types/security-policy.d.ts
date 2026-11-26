declare module "@/lib/cache-policy.mjs" {
  export function isSensitiveBffExchange(input?: {
    hadSession?: boolean;
    authPath?: string;
    media?: boolean;
    upstreamCacheControl?: string;
  }): boolean;
  export function sealCacheHeaders(headers: Headers, sensitive: boolean): Headers;
}

declare module "@/lib/protected-history-policy.mjs" {
  export function protectedRestoreAction(input?: {
    type?: string;
    persisted?: boolean;
    role?: string;
  }): {
    conceal: boolean;
    revalidate: boolean;
    clearSession: boolean;
    navigate: string | null;
    reason: string;
  };
  export function listingProjectionForSession<T extends { pin_precision?: string; lat?: string | null; lng?: string | null }>(
    listing: T | null,
    sessionConfirmed: boolean,
  ): T | null;
  export function listingAuthChangeAction(input?: {
    storedUserPresent?: boolean;
    sessionConfirmed?: boolean;
  }): {
    conceal: boolean;
    reload: boolean;
    sessionConfirmed: boolean;
  };
}
