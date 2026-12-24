// PR-9.68 (ADR-018 amendment, B-1): the owner-grace value returned by
// password-reset confirm is for the BFF only. It is moved into an httpOnly,
// SameSite=Strict cookie scoped to the login route and never reaches page JS.

export const LOGIN_GRACE_COOKIE = "nestfind_login_grace";
export const LOGIN_GRACE_HEADER = "x-nestfind-login-grace";
export const LOGIN_GRACE_PATH = "/api/v1/auth/login";
export const LOGIN_GRACE_MAX_AGE = 10 * 60;

export function loginGraceCookieOptions(production) {
  return {
    httpOnly: true,
    sameSite: /** @type {"strict"} */ ("strict"),
    secure: Boolean(production),
    path: LOGIN_GRACE_PATH,
    maxAge: LOGIN_GRACE_MAX_AGE,
  };
}

/** Split the reset-confirm payload into a browser-safe body and the grace value. */
export function splitLoginGrace(payload) {
  const safe = { ...(payload && typeof payload === "object" ? payload : {}) };
  const grace = typeof safe.login_grace === "string" ? safe.login_grace : "";
  delete safe.login_grace;
  return { safe, grace: grace.length > 0 && grace.length <= 128 ? grace : "" };
}

/**
 * PR-9.69 (NF-SEC-073): the grace cookie is spent only when the upstream
 * evaluated the password (200 success, 400 wrong password).  A throttle refusal
 * (429) or a server fault (5xx) leaves the cookie so the owner can retry.
 */
export function shouldClearLoginGrace(upstreamStatus) {
  return upstreamStatus === 200 || upstreamStatus === 400;
}
