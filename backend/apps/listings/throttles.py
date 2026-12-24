import hashlib

from django.conf import settings
from django.core.cache import caches
from rest_framework.throttling import SimpleRateThrottle


class _SecurityCacheThrottle(SimpleRateThrottle):
    """Rate limiter backed by the dedicated security cache alias."""

    cache = caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]


class GuardianShareIPThrottle(_SecurityCacheThrottle):
    scope = "guardian_share_ip"

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return False

    def get_cache_key(self, request, view):
        return self.cache_format % {
            "scope": self.scope,
            "ident": request.META.get("REMOTE_ADDR", ""),
        }


class GuardianSharePrefixThrottle(_SecurityCacheThrottle):
    scope = "guardian_share_prefix"

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return False

    def get_cache_key(self, request, view):
        token = str(view.kwargs.get("token") or "")
        prefix = token[:16]
        if not prefix:
            return None
        ident = hashlib.sha256(prefix.encode("utf-8")).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


class ContactAccountThrottle(_SecurityCacheThrottle):
    scope = "contact_account"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class ReportIPThrottle(_SecurityCacheThrottle):
    scope = "report"

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return False

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        ident = request.META.get("REMOTE_ADDR", "")
        return self.cache_format % {"scope": self.scope, "ident": ident}


class ReportAccountThrottle(_SecurityCacheThrottle):
    scope = "report_account"

    def allow_request(self, request, view):
        try:
            return super().allow_request(request, view)
        except Exception:
            return False

    def get_cache_key(self, request, view):
        if request.method != "POST" or not getattr(request.user, "is_authenticated", False):
            return None
        return self.cache_format % {"scope": self.scope, "ident": str(request.user.pk)}


class ContactIPThrottle(_SecurityCacheThrottle):
    scope = "contact_ip"

    def get_cache_key(self, request, view):
        # TrustedBFFClientIPMiddleware sets the client address. Never read
        # X-Forwarded-For here.
        ident = request.META.get("REMOTE_ADDR", "")
        return self.cache_format % {"scope": self.scope, "ident": ident}


class CustomPropertyTypeThrottle(_SecurityCacheThrottle):
    """Per-account limit on writes that set a custom property type name."""

    scope = "custom_property_type"

    def get_cache_key(self, request, view):
        if request.method not in ("POST", "PATCH", "PUT"):
            return None
        data = request.data
        name = data.get("custom_property_type_name") if hasattr(data, "get") else None
        if not isinstance(name, str) or not name.strip():
            return None
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}
