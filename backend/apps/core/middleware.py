"""Trusted BFF client-identity boundary for shared security throttles."""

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
