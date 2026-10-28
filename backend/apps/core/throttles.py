"""Shared-cache quotas for authenticated write and polling endpoints."""

from django.conf import settings
from django.core.cache import caches
from rest_framework.throttling import SimpleRateThrottle


class _SecurityCacheThrottle(SimpleRateThrottle):
    cache = caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]

    def account_key(self, request, suffix: str = ""):
        if not request.user or not request.user.is_authenticated:
            return None
        return self.cache_format % {
            "scope": self.scope,
            "ident": f"{request.user.pk}:{suffix}" if suffix else str(request.user.pk),
        }


class ListingCreateThrottle(_SecurityCacheThrottle):
    scope = "listing_create"

    def get_cache_key(self, request, view):
        return self.account_key(request) if request.method == "POST" else None


class ListingPhotoThrottle(_SecurityCacheThrottle):
    scope = "listing_photo"

    def get_cache_key(self, request, view):
        return self.account_key(request) if request.method == "POST" else None


class BriefCreateThrottle(_SecurityCacheThrottle):
    scope = "brief_create"

    def get_cache_key(self, request, view):
        return self.account_key(request) if request.method == "POST" else None


class ChatWriteThrottle(_SecurityCacheThrottle):
    scope = "chat_write"

    def get_cache_key(self, request, view):
        if request.method != "POST":
            return None
        return self.account_key(request, str(view.kwargs.get("brief_id", "")))


class ChatPollThrottle(_SecurityCacheThrottle):
    scope = "chat_poll"

    def get_cache_key(self, request, view):
        if request.method != "GET":
            return None
        return self.account_key(request, str(view.kwargs.get("brief_id", "")))
