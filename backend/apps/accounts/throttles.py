"""Shared-cache auth abuse throttles."""

import hashlib

from django.conf import settings
from django.core.cache import caches
from rest_framework.throttling import SimpleRateThrottle


class _SecurityThrottle(SimpleRateThrottle):
    cache = caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]

    def _ip(self, request) -> str:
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
