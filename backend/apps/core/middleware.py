"""Trusted BFF identity boundary and secret-safe request logging helpers."""

import json
import logging
import re
import time

from django.conf import settings
from django.http import JsonResponse


class TrustedBFFClientIPMiddleware:
    """Accept an identity header only from an explicitly allowlisted BFF peer."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        remote_addr = request.META.get("REMOTE_ADDR", "")
        if remote_addr in settings.TRUSTED_BFF_IPS:
            client_ip = request.META.get("HTTP_X_NESTFIND_CLIENT_IP", "").strip()
            if client_ip:
                request.META["REMOTE_ADDR"] = client_ip
        return self.get_response(request)


class RefuseNullCharacterMiddleware:
    """Refuse addresses with a null character, which PostgreSQL cannot store or search.

    No form sends one. Request bodies are checked by the serializers.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if "%00" in request.get_full_path():
            return JsonResponse(
                {"detail": "The address contains a character that is not allowed."},
                status=400,
            )
        return self.get_response(request)


_CAPABILITY_PATH = re.compile(r"(/(?:api/v1/)?(?:public/)?brief-share/)[^/?#]+")
_RESET_QUERY = re.compile(r"([?&](?:uid|token)=)[^&#\s]+", re.IGNORECASE)


def redact_sensitive_url(value: str) -> str:
    """Remove bearer-style path/query credentials without changing routing."""
    value = _CAPABILITY_PATH.sub(r"\1[REDACTED]", value)
    return _RESET_QUERY.sub(r"\1[REDACTED]", value)


class SensitiveURLLogFilter(logging.Filter):
    """Defence in depth for Django/access/error log records containing request URLs."""

    def filter(self, record):  # noqa: A003 - logging.Filter API name
        try:
            rendered = record.getMessage()
        except Exception:
            return True
        redacted = redact_sensitive_url(rendered)
        if redacted != rendered:
            record.msg = redacted
            record.args = ()
        return True


class SensitiveJSONFormatter(logging.Formatter):
    """Emit a minimal structured record without serializing exception/request data."""

    converter = time.gmtime

    def format(self, record):
        return json.dumps(
            {
                "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%SZ"),
                "level": record.levelname,
                "logger": record.name,
                "message": record.getMessage(),
                "exception_type": (
                    record.exc_info[0].__name__ if record.exc_info else None
                ),
            },
            sort_keys=True,
        )


_SENSITIVE_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/poster/",
    "/api/v1/admin/",
    "/api/v1/seeker/",
    "/api/v1/scout/",
    "/api/v1/briefs/",
    "/admin/",
)


def response_is_sensitive(request) -> bool:
    """Authenticated and private responses must not enter a shared or browser cache."""
    path = request.path or ""
    if any(path.startswith(prefix) for prefix in _SENSITIVE_PREFIXES):
        return True
    if "/brief-share/" in path or "password-reset" in path or "/contact/" in path:
        return True
    if request.META.get("HTTP_AUTHORIZATION"):
        return True
    user = getattr(request, "user", None)
    return bool(user is not None and getattr(user, "is_authenticated", False))


class SensitiveResponseHeadersMiddleware:
    """Private responses are not cached; capability URLs are not forwarded as referrers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path or ""
        if response_is_sensitive(request):
            response["Cache-Control"] = "private, no-store"
            response["Pragma"] = "no-cache"
        if "/brief-share/" in path or "password-reset" in path:
            response["Cache-Control"] = "private, no-store"
            response["Pragma"] = "no-cache"
            response["Referrer-Policy"] = "no-referrer"
        return response
