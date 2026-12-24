"""Shared-cache auth abuse throttles."""

import hashlib
import hmac as _hmac_mod
import logging
import time
from contextlib import contextmanager
from datetime import UTC, datetime

from django.conf import settings
from django.core.cache import caches
from rest_framework.throttling import BaseThrottle, SimpleRateThrottle

logger = logging.getLogger("nestfind.auth")


class _SecurityThrottle(SimpleRateThrottle):
    """Shared security-cache throttle. A cache outage fails closed."""

    cache = caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return False

    def _ip(self, request) -> str:
        # Identity is REMOTE_ADDR after the trusted-BFF middleware. Forwarding
        # headers from an untrusted peer are ignored.
        return request.META.get("REMOTE_ADDR", "")

    def _hash(self, value: str) -> str:
        return hashlib.sha256(value.strip().lower().encode("utf-8")).hexdigest()


class PasswordResetIPThrottle(_SecurityThrottle):
    scope = "password_reset_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self._ip(request)}


class PasswordResetIdentifierThrottle(_SecurityThrottle):
    scope = "password_reset_identifier"

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": self._hash(str(request.data.get("email", ""))),
        }


class PasswordResetConfirmIPThrottle(_SecurityThrottle):
    scope = "password_reset_confirm_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self._ip(request)}


class LoginIPThrottle(_SecurityThrottle):
    scope = "login"

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        return self.cache_format % {"scope": self.scope, "ident": self._ip(request)}


class RegisterIPThrottle(_SecurityThrottle):
    scope = "register"

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        return self.cache_format % {"scope": self.scope, "ident": self._ip(request)}


# ---------------------------------------------------------------------------
# PR-9.47 — per-account failed-login back-off (FE-11)
# ---------------------------------------------------------------------------

# Backoff table: (failure_count_threshold, backoff_duration_seconds).
# Applied in ascending threshold order; the highest matching entry wins.
_LOGIN_BACKOFF_TABLE: tuple[tuple[int, int], ...] = (
    (5, 30),    # >=5  failures ->  30 s
    (10, 120),  # >=10 failures ->   2 min
    (15, 300),  # >=15 failures ->   5 min
    (20, 900),  # >=20 failures ->  15 min  (cap; no permanent lock)
)

# Counter TTL: auto-expire the failure counter after 24 h of inactivity so
# a dormant account is not locked for ever.
_LOGIN_FAIL_COUNTER_TTL = 86_400

# PR-9.68 / NF-SEC-072 (ADR-018 amendment, A-b): each re-arm at the cap doubles
# the cap window, up to 24 h, so the sustained evaluated-guess rate falls to a
# handful per day instead of one per 15 minutes.
_LOGIN_CAP_WINDOW_MAX = 86_400

# PR-9.71 / NF-SEC-075 (ADR-018 amendment, (b) + (c)): escalation outlives each
# 24 h failure counter, so a new counter lifetime cannot restart the quick
# evaluations while an account is being attacked.  Every re-arm refreshes it.
_LOGIN_CAP_N_TTL = 7 * 86_400
# Backstop: at most this many evaluated password attempts per account in a
# rolling 30 days; above it, password logins need a valid owner grant.
_LOGIN_EVAL_CEILING = 100
_LOGIN_EVAL_WINDOW = 30 * 86_400


def _account_key(email: str, prefix: str) -> tuple[str, object]:
    """Return (cache_key, security_cache) for a normalised email.

    The key uses HMAC-SHA256 keyed by SECRET_KEY so the raw email never
    appears in cache keys (ADR-006 amendment PR-9.47).
    """
    secret = settings.SECRET_KEY.encode()
    digest = _hmac_mod.new(
        secret, email.strip().lower().encode("utf-8"), digestmod=hashlib.sha256
    ).hexdigest()
    alias = getattr(settings, "SECURITY_CACHE_ALIAS", "security")
    return f"{prefix}:{digest}", caches[alias]


# ---------------------------------------------------------------------------
# PR-9.67 / NF-SEC-071 -- staff-visible record of accounts held at the cap
# ---------------------------------------------------------------------------

_CAP_INDEX_KEY = "login_cap_index"
_CAP_INDEX_MAX = 200
_cap_failure_logged = False
_cap_index_full_logged = False
_CAP_LOCK_KEY = "login_cap_lock"
_CAP_LOCK_TTL = 5
_CAP_LOCK_WAIT = 2.0


def _key_prefix(email: str) -> str:
    """First 8 hex chars of the account HMAC (the same prefix the log line uses)."""
    fail_key, _ = _account_key(email, "login_fail")
    return fail_key[fail_key.index(":") + 1 :][:8]


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).isoformat().replace("+00:00", "Z")


def _live_cap_index(cache, now: float) -> dict:
    index = cache.get(_CAP_INDEX_KEY) or {}
    return {p: e for p, e in index.items() if e["expires_at"] > now}


@contextmanager
def _cap_lock(cache):
    """Short ``cache.add`` lock so concurrent cap writes cannot drop each other (PR-9.70)."""
    deadline = time.monotonic() + _CAP_LOCK_WAIT
    while not cache.add(_CAP_LOCK_KEY, 1, timeout=_CAP_LOCK_TTL):
        if time.monotonic() >= deadline:
            raise TimeoutError("login cap index lock busy")
        time.sleep(0.005)
    try:
        yield
    finally:
        cache.delete(_CAP_LOCK_KEY)


def _is_registered(email: str) -> bool:
    """One indexed lookup, only when a cap is armed.  Errors count as registered (kept longest)."""
    try:
        from django.contrib.auth import get_user_model

        return (
            get_user_model()
            .objects.filter(email__iexact=email.strip().lower())
            .only("pk")
            .exists()
        )
    except Exception:
        return True


def _write_cap_index(cache, index: dict, now: float) -> None:
    if not index:
        cache.delete(_CAP_INDEX_KEY)
        return
    longest = max(e["expires_at"] for e in index.values())
    cache.set(_CAP_INDEX_KEY, index, timeout=max(int(longest - now) + 60, 60))


def _record_cap_entry_unsafe(
    email: str, count: int, backoff_s: int, window_ends_at: float | None = None
) -> None:
    global _cap_index_full_logged
    _, cache = _account_key(email, "login_fail")
    now = time.time()
    if window_ends_at is None:
        window_ends_at = now + backoff_s
    registered = _is_registered(email)
    prefix = _key_prefix(email)
    with _cap_lock(cache):
        index = _live_cap_index(cache, now)
        previous = index.get(prefix)
        first_seen = previous["first_seen"] if previous else now
        index[prefix] = {
            "first_seen": first_seen,
            "last_seen": now,
            "count": count,
            "backoff_s": backoff_s,
            "window_ends_at": window_ends_at,
            "registered": registered,
            # The entry lives as long as the window it describes (NF-SEC-074).
            "expires_at": max(first_seen + _LOGIN_FAIL_COUNTER_TTL, window_ends_at),
        }
        while len(index) > _CAP_INDEX_MAX:
            # Ended windows go first, then unregistered, then oldest last_seen.
            victim = min(
                index,
                key=lambda p: (
                    index[p]["window_ends_at"] > now,
                    index[p]["registered"],
                    index[p]["last_seen"],
                ),
            )
            if index[victim]["window_ends_at"] > now and not _cap_index_full_logged:
                _cap_index_full_logged = True
                logger.warning("login_cap_index_full")
            del index[victim]
        _write_cap_index(cache, index, now)


def _record_cap_entry(
    email: str, count: int, backoff_s: int, window_ends_at: float | None = None
) -> None:
    """Upsert the cap record.  Never raises and never alters a throttle decision."""
    global _cap_failure_logged
    try:
        _record_cap_entry_unsafe(email, count, backoff_s, window_ends_at)
    except Exception:
        if not _cap_failure_logged:
            _cap_failure_logged = True
            logger.warning("login_cap_record_failed")


def _clear_cap_entry(email: str) -> None:
    _, cache = _account_key(email, "login_fail")
    now = time.time()
    with _cap_lock(cache):
        index = _live_cap_index(cache, now)
        if index.pop(_key_prefix(email), None) is not None or cache.get(_CAP_INDEX_KEY):
            _write_cap_index(cache, index, now)


def list_cap_entries() -> list[dict]:
    """Current cap entries, registered first then newest first.

    Raises on cache failure (the staff view maps it to 503).
    """
    _, cache = _account_key("", "login_fail")
    index = _live_cap_index(cache, time.time())
    rows = sorted(
        index.items(),
        key=lambda kv: (kv[1].get("registered", True), kv[1]["last_seen"]),
        reverse=True,
    )
    return [
        {
            "key_prefix": prefix,
            "first_seen": _iso(e["first_seen"]),
            "last_seen": _iso(e["last_seen"]),
            "count": e["count"],
            "backoff_s": e["backoff_s"],
            "window_ends_at": _iso(e["window_ends_at"]),
            "registered": e["registered"],
            "expires_at": _iso(e["expires_at"]),
        }
        for prefix, e in rows
    ]


def lookup_cap(email: str) -> tuple[str, bool]:
    """Return (key_prefix, at_cap) from the live back-off state (PR-9.70).

    At the cap means a back-off window still running together with a failure
    count at the cap threshold or an escalation count above zero.  The email is
    neither logged nor stored.
    """
    fail_key, cache = _account_key(email, "login_fail")
    backoff_key, _ = _account_key(email, "login_backoff")
    cap_n_key, _ = _account_key(email, "login_cap_n")
    prefix = _key_prefix(email)
    until = cache.get(backoff_key)
    if until is None or until <= time.time():
        return prefix, False
    cap_count = _LOGIN_BACKOFF_TABLE[-1][0]
    at_cap = int(cache.get(fail_key) or 0) >= cap_count or int(cache.get(cap_n_key) or 0) > 0
    return prefix, at_cap


def record_login_failure(email: str) -> None:
    """Increment the per-account failure counter; set a backoff key when a threshold is crossed.

    Called by LoginView on any ValidationError from the login serializer
    (wrong password, inactive account).  Fails open on cache write errors
    so a brief cache hiccup does not silently lock the account; the read
    path in LoginAccountThrottle.allow_request fails closed.
    """
    fail_key, cache = _account_key(email, "login_fail")
    backoff_key, _ = _account_key(email, "login_backoff")
    try:
        count = (cache.get(fail_key) or 0) + 1
        cache.set(fail_key, count, timeout=_LOGIN_FAIL_COUNTER_TTL)
        backoff_seconds = 0
        for threshold, duration in _LOGIN_BACKOFF_TABLE:
            if count >= threshold:
                backoff_seconds = duration
        if backoff_seconds:
            until = time.time() + backoff_seconds
            cache.set(backoff_key, until, timeout=backoff_seconds + 60)
            # Log at the exact threshold crossings to aid alerting (PR-9.5.5).
            if count in {t for t, _ in _LOGIN_BACKOFF_TABLE}:
                # Emit only the first 8 hex chars of the HMAC digest — enough for
                # correlation in logs but not enough to brute-force the email.
                logger.warning(
                    "login_account_spike key_prefix=%s count=%d backoff_s=%d",
                    fail_key[fail_key.index(":") + 1 :][:8],
                    count,
                    backoff_seconds,
                )
    except Exception:
        pass  # Fail open on write; throttle reads fail closed


def reset_login_counter(email: str) -> None:
    """Clear the per-account failure counter and backoff (successful login or password reset)."""
    fail_key, cache = _account_key(email, "login_fail")
    backoff_key, _ = _account_key(email, "login_backoff")
    gate_key, _ = _account_key(email, "login_gate")
    cap_n_key, _ = _account_key(email, "login_cap_n")
    eval_key, _ = _account_key(email, "login_eval30")
    try:
        cache.delete_many([fail_key, backoff_key, gate_key, cap_n_key, eval_key])
    except Exception:
        pass
    try:
        _clear_cap_entry(email)
    except Exception:
        pass


class LoginAccountThrottle(BaseThrottle):
    """Per-account failed-login back-off (PR-9.47 / FE-11, made atomic in PR-9.56 / NF-SEC-061).

    Key: HMAC-SHA256 of the normalised email — no raw email in the cache.
    Returns 429 while the account is in its back-off window.
    A cache outage fails closed (allow_request returns False).

    PR-9.56 amendment (ADR-006): the attempt slot is reserved *atomically
    before* the password is evaluated, using ``cache.add`` + ``cache.incr``.
    Concurrent requests from different IPs are counted before any single
    failure is recorded, so a burst of wrong passwords cannot all bypass the
    threshold by racing the check-then-record gap.

    ``cache.incr`` is atomic on Redis (the required production backend,
    ADR-010).  On Django's ``LocMemCache`` (tests) the GIL and HTTP-processing
    overhead naturally serialise the increments; a re-test with Redis on the
    QEMU rehearsal VM is required before closing NF-SEC-061.

    The view (LoginView) must *not* call ``record_login_failure`` when the
    throttle pre-incremented the counter (i.e. when ``request._login_reserved``
    is set), to avoid double-counting.
    """

    def allow_request(self, request, view) -> bool:  # type: ignore[override]
        if request.method != "POST":
            return True
        email = str(request.data.get("email", ""))
        if not email:
            return True
        try:
            backoff_key, cache = _account_key(email, "login_backoff")
            fail_key, _ = _account_key(email, "login_fail")
            eval_key, _ = _account_key(email, "login_eval30")

            # --- PR-9.71 (c): rolling 30-day ceiling on evaluated attempts ---
            now = time.time()
            recent = [t for t in (cache.get(eval_key) or []) if t > now - _LOGIN_EVAL_WINDOW]
            if len(recent) >= _LOGIN_EVAL_CEILING:
                if self._grant_bypass(request, email):
                    return True
                self._remaining_wait = max(recent[0] + _LOGIN_EVAL_WINDOW - now, 1.0)
                return False

            # --- Check for an existing back-off window first ---
            backoff_until = cache.get(backoff_key)
            if backoff_until is not None:
                remaining = backoff_until - time.time()
                if remaining > 0:
                    # PR-9.68 (B-1 + B-3): a single-use owner grant skips the window once.
                    if self._grant_bypass(request, email):
                        return True
                    self._remaining_wait = float(remaining)
                    return False

            # --- Atomically reserve an attempt slot ---
            # cache.add initialises the counter to 0 only if it does not
            # already exist (atomic on both Redis and LocMemCache).
            # cache.incr bumps it by 1 and returns the new value; on Redis
            # this is a single atomic INCR command (ADR-010 requirement).
            cache.add(fail_key, 0, _LOGIN_FAIL_COUNTER_TTL)
            count = cache.incr(fail_key)

            # Signal to LoginView that the counter was already incremented
            # so the view skips the redundant record_login_failure increment.
            request._login_reserved = True

            # --- Apply threshold table ---
            backoff_seconds = 0
            for threshold, duration in _LOGIN_BACKOFF_TABLE:
                if count >= threshold:
                    backoff_seconds = duration

            # PR-9.71 (b): while escalated (login_cap_n > 0) no window is active
            # here, so arm the escalated cap window directly instead of
            # restarting the quick evaluations of a fresh failure counter.
            cap_n_key, _ = _account_key(email, "login_cap_n")
            cap_n = min(int(cache.get(cap_n_key) or 0), 20)
            if cap_n > 0:
                backoff_seconds = max(backoff_seconds, _LOGIN_BACKOFF_TABLE[-1][1])

            if backoff_seconds:
                # PR-9.61 / NF-SEC-065 (ADR-018): the attempt that arms a window
                # is itself evaluated (so the 5th attempt with the correct
                # password succeeds) and the back-off applies from the next
                # request.  A per-window gate keeps the NF-SEC-061 bound: of any
                # racing requests that cross a threshold, exactly one wins
                # ``cache.add`` and is evaluated; the rest get 429.  The gate
                # expires with the window.
                gate_key, _ = _account_key(email, "login_gate")
                at_cap = backoff_seconds >= _LOGIN_BACKOFF_TABLE[-1][1]
                if at_cap:
                    # PR-9.68 / A-b: double the cap window after each re-arm.
                    backoff_seconds = min(backoff_seconds * (2**cap_n), _LOGIN_CAP_WINDOW_MAX)
                if not cache.add(gate_key, count, backoff_seconds):
                    if self._grant_bypass(request, email):
                        return True
                    self._remaining_wait = float(backoff_seconds)
                    return False
                if at_cap:
                    cache.set(cap_n_key, cap_n + 1, timeout=_LOGIN_CAP_N_TTL)
                until = time.time() + backoff_seconds
                cache.set(backoff_key, until, timeout=backoff_seconds + 60)
                key_prefix = fail_key[fail_key.index(":") + 1 :][:8]
                # Log at exact threshold crossings (PR-9.5.5 observability).
                if count in {t for t, _ in _LOGIN_BACKOFF_TABLE}:
                    logger.warning(
                        "login_account_spike key_prefix=%s count=%d backoff_s=%d",
                        key_prefix,
                        count,
                        backoff_seconds,
                    )
                # PR-9.61 option 4: staff signal while an account sits at the
                # cap.  One win of the window gate = one line per window.  No email.
                if at_cap:
                    logger.warning(
                        "login_account_at_cap key_prefix=%s count=%d backoff_s=%d",
                        key_prefix,
                        count,
                        backoff_seconds,
                    )
                    _record_cap_entry(email, count, backoff_seconds, until)

            # Reached only by an attempt that will be evaluated (below-threshold
            # or the gate winner): count it toward the 30-day ceiling.
            recent.append(now)
            cache.set(eval_key, recent[-_LOGIN_EVAL_CEILING:], timeout=_LOGIN_EVAL_WINDOW)
            return True
        except Exception:
            return False  # Fail closed on cache outage

    @staticmethod
    def _grant_bypass(request, email: str) -> bool:
        """True when the request carries a valid owner grant (PR-9.68, PR-9.69).

        The grant is only peeked here and the request is marked with
        ``request._login_grant``.  ``LoginView.post`` consumes it atomically
        immediately before the password is evaluated, so a request refused by
        any other throttle never spends it (NF-SEC-073).  The password must
        still be correct to log in.  Any error or mismatch falls through to the
        normal refusal.
        """
        try:
            from django.contrib.auth import get_user_model

            from .login_grants import peek_grant

            grace = request.META.get("HTTP_X_NESTFIND_LOGIN_GRACE")
            link = request.data.get("one_time_token") if hasattr(request.data, "get") else None
            if not grace and not link:
                return False
            user = (
                get_user_model()
                .objects.filter(email__iexact=email.strip().lower())
                .only("pk", "auth_version")
                .first()
            )
            if user is None:
                return False
            if grace and peek_grant(user, "grace", grace):
                request._login_grant = ("grace", grace)
                return True
            if link and peek_grant(user, "link", link):
                request._login_grant = ("link", link)
                return True
            return False
        except Exception:
            return False

    def wait(self) -> float:  # type: ignore[override]
        return getattr(self, "_remaining_wait", 0.0)
