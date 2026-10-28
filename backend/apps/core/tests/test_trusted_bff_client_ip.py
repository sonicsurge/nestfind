from django.test import RequestFactory, override_settings

from apps.core.middleware import TrustedBFFClientIPMiddleware


def _echo_remote_addr(request):
    return request.META.get("REMOTE_ADDR")


def test_untrusted_peer_cannot_choose_throttle_identity():
    request = RequestFactory().get(
        "/api/v1/listings/",
        HTTP_X_NESTFIND_CLIENT_IP="203.0.113.10",
        REMOTE_ADDR="198.51.100.20",
    )
    with override_settings(TRUSTED_BFF_IPS={"127.0.0.1"}):
        assert TrustedBFFClientIPMiddleware(_echo_remote_addr)(request) == "198.51.100.20"


def test_allowlisted_bff_conveys_edge_identity():
    request = RequestFactory().get(
        "/api/v1/listings/",
        HTTP_X_NESTFIND_CLIENT_IP="203.0.113.10",
        REMOTE_ADDR="127.0.0.1",
    )
    with override_settings(TRUSTED_BFF_IPS={"127.0.0.1"}):
        assert TrustedBFFClientIPMiddleware(_echo_remote_addr)(request) == "203.0.113.10"
