"""Single-use login grants (PR-9.68, ADR-018 amendment B-1 + B-3).

Two grant kinds let an owner who just reset a password skip the per-account
login back-off once, and only when the correct password is presented:

* ``grace``: returned in the reset-confirm response for the BFF, which keeps it
  in an httpOnly cookie and forwards it as a header (about 10 minutes).
* ``link``: a one-time token in an emailed link, for a different device.

Both are random values; only a keyed digest is stored in the security cache
(no model, no raw value, no raw email in any key).  Verification compares the
digest in constant time, checks the user's pk and ``auth_version``, and
consumes the grant atomically (``cache.delete`` returns True for exactly one
caller), so a value works once.  Expiry is the cache TTL.
"""

from __future__ import annotations

import hashlib
import hmac as _hmac_mod
import secrets
from typing import Literal

from django.conf import settings
from django.core.cache import caches
from django.core.mail import send_mail

GrantKind = Literal["grace", "link"]

_TTL = {"grace": 600, "link": 1800}
_MAX_LEN = 128


def _cache():
    return caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]


def _digest(kind: str, value: str) -> str:
    return _hmac_mod.new(
        settings.SECRET_KEY.encode(), f"{kind}:{value}".encode(), digestmod=hashlib.sha256
    ).hexdigest()


def _key(kind: str, digest: str) -> str:
    return f"login_{kind}:{digest}"


def issue_grant(user, kind: GrantKind) -> str:
    """Create a grant bound to ``user.pk`` and the current ``auth_version``."""
    value = secrets.token_urlsafe(32)
    digest = _digest(kind, value)
    _cache().set(
        _key(kind, digest),
        {"digest": digest, "pk": str(user.pk), "av": int(user.auth_version)},
        timeout=_TTL[kind],
    )
    return value


def _valid_record(user, kind: GrantKind, value: object):
    """Return (key, record) when ``value`` is a live grant bound to this user, else None."""
    if not isinstance(value, str) or not value or len(value) > _MAX_LEN:
        return None
    digest = _digest(kind, value)
    key = _key(kind, digest)
    record = _cache().get(key)
    if not isinstance(record, dict):
        return None
    if not _hmac_mod.compare_digest(str(record.get("digest", "")), digest):
        return None
    if record.get("pk") != str(user.pk) or record.get("av") != int(user.auth_version):
        return None
    return key, record


def peek_grant(user, kind: GrantKind, value: object) -> bool:
    """Non-destructive validity check (PR-9.69).  Never spends the grant."""
    return _valid_record(user, kind, value) is not None


def consume_grant(user, kind: GrantKind, value: object) -> bool:
    """True at most once for a valid, unexpired grant of this user and auth_version."""
    found = _valid_record(user, kind, value)
    if found is None:
        return False
    return bool(_cache().delete(found[0]))


def send_login_link_email(user, token: str) -> None:
    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
    url = f"{frontend}/login?one_time={token}"
    send_mail(
        subject="Your Nestfind one-time sign-in link",
        message=(
            "Your password was just reset.\n\n"
            "If signing in is blocked because of earlier failed attempts, open this link "
            "and enter your new password. The link works once, for 30 minutes, and does "
            f"not sign you in without your password:\n\n{url}\n\n"
            "If you did not reset your password, contact support."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )
