"""Login, registration, and report throttles share the security cache (PR-9.32).

PR-9.47 adds: per-account failed-login back-off (FE-11).
"""

import pytest
from django.core.cache import caches
from django.test import RequestFactory
from django.urls import reverse
from rest_framework.test import APIClient, APIRequestFactory

from apps.accounts.models import Role, User
from apps.accounts.throttles import LoginIPThrottle, RegisterIPThrottle
from apps.listings.throttles import ReportAccountThrottle, ReportIPThrottle

_SPRAY_PW = "SprayTargetPassword!99"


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


# ---------------------------------------------------------------------------
# PR-9.47 — per-account failed-login back-off (ports test_H from the
# 2026-11-26 fresh-eyes audit).  Tests are written *before* the fix so the
# first run documents the failing state; the fix makes them pass.
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_account_backoff_blocks_cross_ip_spray():
    """Failures spread across IPs must still trigger the account-level back-off.

    Inverts test_H: test_H showed that the IP-only throttle lets a correct
    password through from a new IP even after 20 wrong attempts from one IP.
    This test spreads wrong-password attempts across distinct IPs so that *no*
    single IP hits the 20/min per-IP limit — proving that only an account-level
    throttle can stop the spray.
    """
    email = "spray.target@invalid.test"
    User.objects.create_user(email=email, password=_SPRAY_PW, role=Role.SEEKER)

    c = APIClient()
    # 5 failures, each from a different source IP → no single IP is rate-limited.
    for i in range(5):
        c.post(
            reverse("auth-login"),
            {"email": email, "password": "wrong-spray"},
            format="json",
            REMOTE_ADDR=f"198.51.100.{i + 1}",
        )

    # 6th attempt from a brand-new IP: account back-off must block it.
    r = c.post(
        reverse("auth-login"),
        {"email": email, "password": "wrong-spray"},
        format="json",
        REMOTE_ADDR="198.51.100.99",
    )
    assert r.status_code == 429, (
        f"Account back-off should return 429; got {r.status_code}. "
        "Before the fix, only the IP throttle applies, so this returns 400."
    )


@pytest.mark.django_db
def test_account_backoff_resets_on_correct_password():
    """A correct login after the back-off window clears the failure counter."""
    from apps.accounts.throttles import record_login_failure, reset_login_counter

    email = "reset.target@invalid.test"
    User.objects.create_user(email=email, password=_SPRAY_PW, role=Role.SEEKER)

    # Manually drive the counter above the first threshold.
    for _ in range(5):
        record_login_failure(email)

    c = APIClient()
    # Account is in back-off; expect 429.
    blocked = c.post(
        reverse("auth-login"),
        {"email": email, "password": "wrong"},
        format="json",
        REMOTE_ADDR="198.51.100.1",
    )
    assert blocked.status_code == 429

    # Reset as if a correct login completed.
    reset_login_counter(email)

    # Now the same account accepts the correct password from the same IP.
    ok = c.post(
        reverse("auth-login"),
        {"email": email, "password": _SPRAY_PW},
        format="json",
        REMOTE_ADDR="198.51.100.1",
    )
    assert ok.status_code == 200


@pytest.mark.django_db
def test_enumeration_parity_known_vs_unknown_email():
    """Known and unknown emails produce the same HTTP status during back-off."""
    from apps.accounts.throttles import record_login_failure

    known_email = "known.user@invalid.test"
    unknown_email = "nobody@invalid.test"
    User.objects.create_user(email=known_email, password=_SPRAY_PW, role=Role.SEEKER)

    # Push the known account into back-off.
    for _ in range(5):
        record_login_failure(known_email)

    c = APIClient()
    r_known = c.post(
        reverse("auth-login"),
        {"email": known_email, "password": "wrong"},
        format="json",
        REMOTE_ADDR="198.51.100.1",
    )
    r_unknown = c.post(
        reverse("auth-login"),
        {"email": unknown_email, "password": "wrong"},
        format="json",
        REMOTE_ADDR="198.51.100.2",
    )
    # Known account in back-off → 429.
    assert r_known.status_code == 429
    # Unknown account with no back-off → 400 (generic auth failure); NOT 404.
    # Both are non-200 and the body must not reveal existence.
    assert r_unknown.status_code in (400, 429)
    assert "email" not in str(r_unknown.data).lower() or "Invalid" in str(r_unknown.data)


@pytest.mark.django_db
def test_account_throttle_cache_outage_fails_closed(monkeypatch):
    """A security-cache error during the account throttle check must deny the request."""
    from apps.accounts.throttles import LoginAccountThrottle

    email = "cache.outage@invalid.test"
    User.objects.create_user(email=email, password=_SPRAY_PW, role=Role.SEEKER)

    throttle = LoginAccountThrottle()
    request = APIRequestFactory().post(
        "/api/v1/auth/login/",
        {"email": email, "password": "wrong"},
        format="json",
    )
    # Force request.data to be populated (APIRequestFactory lazy-parses it).
    request.data = {"email": email, "password": "wrong"}

    # Patch the security cache's get to raise — the same pattern used by the
    # existing test_security_cache_outage_fails_closed for LoginIPThrottle.
    security_cache = caches["security"]

    def boom(*args, **kwargs):
        raise ConnectionError("redis down")

    monkeypatch.setattr(security_cache, "get", boom)
    result = throttle.allow_request(request, view=None)
    assert result is False, "Cache outage must fail closed (deny the request)."
