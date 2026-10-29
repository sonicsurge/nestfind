"""Trusted BFF identity boundary and secret-safe request logging helpers."""

import logging
import re

from django.conf import settings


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


class SensitiveResponseHeadersMiddleware:
    """Capability and reset endpoints must not be cached or forwarded as referrers."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        if "/brief-share/" in path or "password-reset" in path:
            response["Cache-Control"] = "no-store"
            response["Referrer-Policy"] = "no-referrer"
        return response
