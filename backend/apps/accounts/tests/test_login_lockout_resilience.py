"""Login lockout resilience (PR-9.61 / NF-SEC-065, ADR-018 options 1 + 4).

Ported from the 2026-11-27 autopilot round-2 audit
(docs/security/pre-pr10/reaudits/2026-11-27-autopilot-round-2/audit_tests/).
The ``_open`` audit tests asserted the insecure behaviour; here they assert
the safe behaviour:

* a successful password reset clears the per-account back-off, so the owner
  always has a recovery path (option 1);
* the 5th attempt is evaluated (off-by-one fix, ADR-018 question 2) while the
  NF-SEC-061 burst bound of at most 5 evaluations still holds;
* a ``login_account_at_cap`` warning (no email) is logged once per window (option 4).
"""

from __future__ import annotations

import logging

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import caches
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts import throttles as acct_throttles
from apps.accounts.models import Role, User
from apps.accounts.serializers import make_password_reset_uid

PW = "Synthetic!Lockout-9.61"
EMAIL = "lockout.nfsec065@audit.invalid"


@pytest.fixture(autouse=True)
def _clear_caches():
    for cache in caches.all():
        cache.clear()
    yield
    for cache in caches.all():
        cache.clear()


@pytest.fixture
def seeker(db):
    return User.objects.create_user(email=EMAIL, password=PW, role=Role.SEEKER)


def _reset(client, user, new_pw):
    return client.post(
        reverse("auth-password-reset-confirm"),
        {
            "uid": make_password_reset_uid(user),
            "token": default_token_generator.make_token(user),
            "password": new_pw,
        },
        format="json",
    )


@pytest.mark.django_db
def test_NFSEC065_password_reset_lifts_backoff(seeker):
    c = APIClient()
    login = reverse("auth-login")
    for _ in range(6):
        c.post(login, {"email": seeker.email, "password": "wrong-password-x"}, format="json")
    assert c.post(login, {"email": seeker.email, "password": "wrong-password-x"}, format="json").status_code == 429
    new_pw = PW + "-new"
    r = _reset(c, seeker, new_pw)
    assert r.status_code == 200, r.content
    r2 = c.post(login, {"email": seeker.email, "password": new_pw}, format="json")
    assert r2.status_code == 200, r2.content


@pytest.mark.django_db
def test_NFSEC065_attacker_cannot_keep_victim_locked_out_after_reset(seeker, monkeypatch):
    """6 h fake-clock attack; one reset part-way restores access for the owner."""
    now = [1_900_000_000.0]
    monkeypatch.setattr(acct_throttles.time, "time", lambda: now[0])
    attacker = APIClient()
    victim = APIClient()
    login = reverse("auth-login")
    ip = 0

    def wrong():
        nonlocal ip
        ip += 1
        return attacker.post(
            login,
            {"email": seeker.email, "password": "wrong-password-x"},
            format="json",
            REMOTE_ADDR=f"203.0.113.{ip % 250 + 1}",
        ).status_code

    for _ in range(5):
        wrong()
    current_pw = PW
    reset_done = False
    victim_codes_after_reset = []
    for step in range(6 * 60):
        now[0] += 60
        backoff_key, cache = acct_throttles._account_key(seeker.email, "login_backoff")
        until = cache.get(backoff_key)
        if until is None or until <= now[0]:
            wrong()
        if step == 180 and not reset_done:
            current_pw = PW + "-new"
            assert _reset(victim, seeker, current_pw).status_code == 200
            reset_done = True
            # The very next owner login with the new password succeeds.
            r = victim.post(login, {"email": seeker.email, "password": current_pw},
                            format="json", REMOTE_ADDR="192.0.2.10")
            assert r.status_code == 200, r.content
            victim_codes_after_reset.append(r.status_code)
    assert reset_done
    assert victim_codes_after_reset == [200]


@pytest.mark.django_db
def test_NFSEC065_correct_password_accepted_on_fifth_attempt(seeker):
    """Off-by-one fixed (ADR-018): after 4 typos the 5th attempt is evaluated."""
    c = APIClient()
    for _ in range(4):
        r = c.post(reverse("auth-login"), {"email": seeker.email, "password": "typo-password-x"}, format="json")
        assert r.status_code == 400
    r = c.post(reverse("auth-login"), {"email": seeker.email, "password": PW}, format="json")
    assert r.status_code == 200, r.content


@pytest.mark.django_db
def test_NFSEC065_sixth_attempt_after_five_failures_is_backed_off(seeker):
    c = APIClient()
    codes = [
        c.post(reverse("auth-login"), {"email": seeker.email, "password": "typo-password-x"},
               format="json").status_code
        for _ in range(5)
    ]
    assert codes == [400] * 5
    r = c.post(reverse("auth-login"), {"email": seeker.email, "password": PW}, format="json")
    assert r.status_code == 429


@pytest.mark.django_db
def test_NFSEC065_cap_alert_logged_once_per_window_without_email(seeker, monkeypatch, caplog):
    now = [1_900_000_000.0]
    monkeypatch.setattr(acct_throttles.time, "time", lambda: now[0])
    c = APIClient()
    login = reverse("auth-login")
    caplog.set_level(logging.WARNING, logger="nestfind.auth")
    # PR-9.67: nestfind.auth no longer propagates to root, so attach caplog's
    # handler to the logger itself (harness only; assertions are unchanged).
    logging.getLogger("nestfind.auth").addHandler(caplog.handler)

    def wrong():
        return c.post(login, {"email": seeker.email, "password": "wrong-password-x"}, format="json")

    # Drive the account to the cap, stepping past each back-off window.
    for _ in range(40):
        wrong()
        now[0] += 1000  # longer than the 15 min cap window
    cap_records = [r for r in caplog.records if "login_account_at_cap" in r.getMessage()]
    assert len(cap_records) >= 1
    for rec in caplog.records:
        assert seeker.email not in rec.getMessage()
        assert "audit.invalid" not in rec.getMessage()
    # Requests denied inside one window never add more alerts.
    wrong()  # window expired: one evaluated attempt re-arms it (one alert)
    before = len([r for r in caplog.records if "login_account_at_cap" in r.getMessage()])
    for _ in range(5):
        assert wrong().status_code == 429
    after = len([r for r in caplog.records if "login_account_at_cap" in r.getMessage()])
    logging.getLogger("nestfind.auth").removeHandler(caplog.handler)
    assert after == before
