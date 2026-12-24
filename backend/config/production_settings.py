"""Fail-closed settings for an explicitly configured Nestfind production deployment."""

import ipaddress
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

from .settings import *  # noqa: F403

_DEV_SECRET = "dev-only-insecure-secret-key-change-me-32b+"
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _forbidden_origin_ip(host: str) -> bool:
    """Reject loopback, unspecified, link-local, multicast, and reserved literals.

    DNS names stay allowed. IPv4-mapped IPv6 and inet_aton spellings such as
    127.1 or a decimal loopback are folded back to the address they mean.
    """
    bare = host.split("%", 1)[0].strip("[]")
    candidates: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    try:
        parsed = ipaddress.ip_address(bare)
    except ValueError:
        parsed = None
    if parsed is not None:
        candidates.append(parsed)
        mapped = getattr(parsed, "ipv4_mapped", None)
        if mapped is not None:
            candidates.append(mapped)
    else:
        try:
            candidates.append(ipaddress.IPv4Address(socket.inet_aton(bare)))
        except OSError:
            return False
    return any(
        ip.is_loopback
        or ip.is_unspecified
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        for ip in candidates
    )


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is required in production settings.")
    return value


def _csv(name: str) -> list[str]:
    return [value.strip() for value in _required(name).split(",") if value.strip()]


def _canonical_https_origin(name: str, value: str) -> str:
    """Accept scheme, host, and an optional valid port. Nothing else is an origin."""
    parsed = urlparse(value)
    if (
        parsed.scheme != "https"
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise RuntimeError(f"{name} must contain canonical https origins only.")
    host = parsed.hostname
    if not host or host in _LOOPBACK_HOSTS or _forbidden_origin_ip(host):
        raise RuntimeError(f"{name} must contain canonical https origins only.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise RuntimeError(f"{name} must contain canonical https origins only.") from exc
    if port is not None and not 1 <= port <= 65535:
        raise RuntimeError(f"{name} must contain canonical https origins only.")
    display_host = f"[{host}]" if ":" in host else host
    if port is None:
        return f"https://{display_host}"
    return f"https://{display_host}:{port}"


def _https_origins(name: str) -> list[str]:
    values = _csv(name)
    if not values:
        raise RuntimeError(f"{name} must contain canonical https origins only.")
    return [_canonical_https_origin(name, value) for value in values]


def _production_path(name: str) -> Path:
    raw = _required(name)
    path = Path(raw).resolve()
    if not path.is_absolute():
        raise RuntimeError(f"{name} must be an absolute path in production settings.")
    return path


if os.getenv("DEBUG", "").lower() in ("1", "true", "yes"):
    raise RuntimeError("DEBUG must be false in production settings.")
DEBUG = False

SECRET_KEY = _required("SECRET_KEY")
if SECRET_KEY == _DEV_SECRET or len(SECRET_KEY) < 50:
    raise RuntimeError("SECRET_KEY must be a unique production secret of at least 50 characters.")

ALLOWED_HOSTS = _csv("ALLOWED_HOSTS")
if any(host in _LOOPBACK_HOSTS or host == "*" for host in ALLOWED_HOSTS):
    raise RuntimeError("ALLOWED_HOSTS must not contain loopback hosts or '*'.")

DATABASE_URL = _required("DATABASE_URL")
database_host = urlparse(DATABASE_URL).hostname
if database_host in _LOOPBACK_HOSTS:
    raise RuntimeError("DATABASE_URL must use a private service hostname, not loopback.")
DATABASES = {
    "default": dj_database_url.parse(  # noqa: F405 - imported from base settings
        DATABASE_URL,
        conn_max_age=600,
        # A database restart ends kept connections. Test one before using it again.
        conn_health_checks=True,
        engine="django.db.backends.postgresql",
    )
}

FRONTEND_URL = _https_origins("FRONTEND_URL")[0]
CORS_ALLOWED_ORIGINS = _https_origins("CORS_ORIGINS")
if FRONTEND_URL not in CORS_ALLOWED_ORIGINS:
    raise RuntimeError("CORS_ORIGINS must include FRONTEND_URL.")
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

if "console" in _required("EMAIL_BACKEND"):
    raise RuntimeError("EMAIL_BACKEND must not use Django's console backend in production.")
if _required("DEFAULT_FROM_EMAIL").endswith(".local"):
    raise RuntimeError("DEFAULT_FROM_EMAIL must be a production mailbox.")


def _assert_production_privacy_mailbox(name: str) -> str:
    """Reject missing or doc-placeholder privacy-support addresses (NF-SEC-042).

    QEMU rehearsal may use a Mailpit-backed synthetic host that is not in this
    denylist; live staging/production must use a monitored operator mailbox.
    """
    value = _required(name).strip()
    lowered = value.lower()
    host = lowered.rsplit("@", 1)[-1] if "@" in lowered else ""
    placeholder_hosts = {
        "example.com",
        "example.org",
        "example.net",
        "localhost",
        "nestfind.local",
    }
    placeholder_addresses = {
        "privacy@nestfind.local",
        "privacy@example.com",
        "support@nestfind.local",
        "support@example.com",
    }
    if (
        "@" not in lowered
        or lowered in placeholder_addresses
        or host in placeholder_hosts
        or host.endswith(".local")
    ):
        raise RuntimeError(
            f"{name} must be a non-placeholder production mailbox "
            "(see docs/security/data-flow-inventory.md mailbox smoke test)."
        )
    return value


PRIVACY_SUPPORT_EMAIL = _assert_production_privacy_mailbox("PRIVACY_SUPPORT_EMAIL")
_required("SECURITY_CACHE_URL")
_required("TRUSTED_BFF_IPS")

STATIC_ROOT = _production_path("STATIC_ROOT")
MEDIA_ROOT = _production_path("MEDIA_ROOT")
PRIVATE_MEDIA_ROOT = _production_path("PRIVATE_MEDIA_ROOT")
_storage_roots = (STATIC_ROOT, MEDIA_ROOT, PRIVATE_MEDIA_ROOT)
if any(
    left == right or left in right.parents or right in left.parents
    for index, left in enumerate(_storage_roots)
    for right in _storage_roots[index + 1 :]
):
    raise RuntimeError("STATIC_ROOT, MEDIA_ROOT, and PRIVATE_MEDIA_ROOT must be distinct, non-nested roots.")

SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31_536_000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "no-referrer"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
