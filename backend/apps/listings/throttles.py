from django.conf import settings
from django.core.cache import caches
from rest_framework.throttling import SimpleRateThrottle


class _SecurityCacheThrottle(SimpleRateThrottle):
    """Rate limiter backed by the dedicated security cache alias."""

    cache = caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]


class ContactAccountThrottle(_SecurityCacheThrottle):
    scope = "contact_account"

    def get_cache_key(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class ContactIPThrottle(_SecurityCacheThrottle):
    scope = "contact_ip"

    def get_cache_key(self, request, view):
        # SEC-04 owns trusted-proxy/X-Forwarded-For handling. Do not trust it here.
        ident = request.META.get("REMOTE_ADDR", "")
        return self.cache_format % {"scope": self.scope, "ident": ident}
