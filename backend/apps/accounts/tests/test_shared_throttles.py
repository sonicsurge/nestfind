"""Login, registration, and report throttles share the security cache (PR-9.32)."""

from django.core.cache import caches
from django.test import RequestFactory
from rest_framework.test import APIRequestFactory

from apps.accounts.throttles import LoginIPThrottle, RegisterIPThrottle
from apps.listings.throttles import ReportAccountThrottle, ReportIPThrottle


def test_public_abuse_throttles_use_security_cache_not_default():
    for throttle in (
        LoginIPThrottle(),
        RegisterIPThrottle(),
        ReportIPThrottle(),
        ReportAccountThrottle(),
    ):
        assert throttle.cache is caches["security"]
        assert throttle.cache is not caches["default"]


def test_forwarding_headers_do_not_choose_the_throttle_identity():
    request = RequestFactory().post(
        "/api/v1/auth/login/",
        HTTP_X_FORWARDED_FOR="198.51.100.9",
        REMOTE_ADDR="203.0.113.8",
    )
    key = LoginIPThrottle().get_cache_key(request, view=None)
    assert key is not None
    assert key.endswith("203.0.113.8")
    assert "198.51.100.9" not in key


def test_security_cache_outage_fails_closed(monkeypatch):
    throttle = LoginIPThrottle()

    def boom(*args, **kwargs):
        raise ConnectionError("redis unavailable")

    monkeypatch.setattr(throttle.cache, "get", boom)
    request = APIRequestFactory().post("/api/v1/auth/login/")
    assert throttle.allow_request(request, view=None) is False
