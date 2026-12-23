"""Login guess budget and owner grace (PR-9.68 / NF-SEC-072, NF-SEC-070, ADR-018 amendment).

Ported from the 2026-12-23 autopilot round-4 audit
(``test_NEW_NFSEC072_daily_password_guess_budget_rose_open`` and
``test_NEW_NFSEC070_continuous_attacker_relocks_after_reset_open``) with the
insecure assertions inverted to the accepted behaviour (A-b escalating cap,
B-1 owner-grace header, B-3 emailed one-time login link).
"""

from __future__ import annotations

import re

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import caches
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts import throttles as acct_throttles
from apps.accounts.models import Role, User
from apps.accounts.serializers import make_password_reset_uid

PW = "AuditSynthetic!2026-12-23-r4"
START = 1_900_000_000.0
GRACE_HEADER = "HTTP_X_NESTFIND_LOGIN_GRACE"
# ADR-018 amendment: evaluated wrong guesses per account in one counter lifetime
# (24 h) under a rotating-IP attacker.  Measured value is recorded in ADR-018.
DAILY_EVALUATED_BOUND = 26


@pytest.fixture(autouse=True)
def _clear_caches():
    for cache in caches.all():
        cache.clear()
    acct_throttles._cap_failure_logged = False
    yield
    for cache in caches.all():
        cache.clear()


@pytest.fixture
def clock(monkeypatch):
    now = [START]
    monkeypatch.setattr(acct_throttles.time, "time", lambda: now[0])
    return now


@pytest.fixture
def seeker(db):
    return User.objects.create_user(email="r4.seeker@audit.invalid", password=PW, role=Role.SEEKER)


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


def _poll_and_reset(seeker, clock, new_pw):
    """One minute of 1 req/s attacker polling over 4 IPs, an owner reset, 15 s more polling."""
    attacker, owner = APIClient(), APIClient()
    login = reverse("auth-login")
    ip = [0]

    def tick():
        ip[0] += 1
        attacker.post(
            login,
            {"email": seeker.email, "password": "wrong-password-x"},
            format="json",
            REMOTE_ADDR=f"203.0.113.{ip[0] % 4 + 1}",
        )

    for _ in range(60):
        tick()
        clock[0] += 1
    reset = _reset(owner, seeker, new_pw)
    assert reset.status_code == 200
    for _ in range(15):
        tick()
        clock[0] += 1
    return owner, reset, login


@pytest.mark.django_db
def test_NFSEC072_daily_password_guess_budget_is_bounded(seeker, clock):
    """A-b: the cap window doubles after each re-arm, so a patient rotating-IP attacker
    gets at most DAILY_EVALUATED_BOUND evaluated guesses per 24 h counter lifetime
    (the audit measured 113 before the fix)."""
    attacker = APIClient()
    login = reverse("auth-login")
    evaluated = refused = ip = 0
    end = clock[0] + 86_400 - 120
    while clock[0] < end:
        backoff_key, cache = acct_throttles._account_key(seeker.email, "login_backoff")
        until = cache.get(backoff_key)
        if until is None or until <= clock[0]:
            ip += 1
            code = attacker.post(
                login,
                {"email": seeker.email, "password": f"guess-{ip}-x"},
                format="json",
                REMOTE_ADDR=f"203.0.113.{ip % 250 + 1}",
            ).status_code
            if code == 400:
                evaluated += 1
            elif code == 429:
                refused += 1
        clock[0] += 5
    assert evaluated <= DAILY_EVALUATED_BOUND, evaluated
    assert evaluated >= 20  # the thresholds below the cap are still evaluated


@pytest.mark.django_db
def test_NFSEC072_cap_window_doubles_up_to_24h(seeker, clock):
    seen = []
    attacker = APIClient()
    login = reverse("auth-login")
    backoff_key, cache = acct_throttles._account_key(seeker.email, "login_backoff")
    for i in range(400):
        until = cache.get(backoff_key)
        if until is not None and until > clock[0]:
            clock[0] = until + 0.5
        attacker.post(login, {"email": seeker.email, "password": "wrong-password-x"},
                      format="json", REMOTE_ADDR=f"203.0.113.{i % 200 + 1}")
        until = cache.get(backoff_key)
        if until is not None and until > clock[0]:
            seen.append(round(until - clock[0]))
        if len(seen) >= 14 and seen[-1] == 86_400:
            break
    caps = [w for w in seen if w >= 900]
    assert caps[:5] == [900, 1800, 3600, 7200, 14400]
    assert max(seen) == 86_400
    assert all(w <= 86_400 for w in seen)


@pytest.mark.django_db
def test_NFSEC070_owner_login_survives_continuous_attacker_with_grace(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    assert grace and isinstance(grace, str)
    # Without the grace value the attacker-armed window still refuses the owner.
    r = owner.post(login, {"email": seeker.email, "password": PW + "-new"},
                   format="json", REMOTE_ADDR="192.0.2.10")
    assert r.status_code == 429
    # With it (and the correct password) the owner gets in.
    r = owner.post(login, {"email": seeker.email, "password": PW + "-new"}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 200, r.content


@pytest.mark.django_db
def test_NFSEC070_control_no_attacker_after_reset(seeker, clock):
    owner = APIClient()
    assert _reset(owner, seeker, PW + "-new").status_code == 200
    r = owner.post(reverse("auth-login"), {"email": seeker.email, "password": PW + "-new"},
                   format="json", REMOTE_ADDR="192.0.2.10")
    assert r.status_code == 200


@pytest.mark.django_db
def test_grace_is_single_use(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    body = {"email": seeker.email, "password": PW + "-new"}
    assert owner.post(login, body, format="json", **{GRACE_HEADER: grace}).status_code == 200
    # Re-arm the back-off and replay the consumed value: refused.
    for i in range(6):
        APIClient().post(login, {"email": seeker.email, "password": "wrong-password-x"},
                         format="json", REMOTE_ADDR=f"203.0.113.{i + 1}")
    r = owner.post(login, body, format="json", REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 429


@pytest.mark.django_db
def test_grace_is_useless_without_correct_password(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    r = owner.post(login, {"email": seeker.email, "password": "wrong-password-x"}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 400
    # It was consumed by that one evaluation: a second try is refused.
    r = owner.post(login, {"email": seeker.email, "password": PW + "-new"}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 429


@pytest.mark.django_db
def test_grace_expires(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    clock[0] += 601
    # The 24 h counter and window may be over; force an active window to isolate expiry.
    backoff_key, cache = acct_throttles._account_key(seeker.email, "login_backoff")
    cache.set(backoff_key, clock[0] + 300, timeout=400)
    r = owner.post(login, {"email": seeker.email, "password": PW + "-new"}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 429


@pytest.mark.django_db
def test_grace_rejected_after_auth_version_change(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    User.objects.filter(pk=seeker.pk).update(auth_version=seeker.auth_version + 50)
    r = owner.post(login, {"email": seeker.email, "password": PW + "-new"}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 429


@pytest.mark.django_db
def test_grace_bound_to_user(seeker, clock):
    other = User.objects.create_user(email="r4.other@audit.invalid", password=PW, role=Role.SEEKER)
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    backoff_key, cache = acct_throttles._account_key(other.email, "login_backoff")
    cache.set(backoff_key, clock[0] + 300, timeout=400)
    r = owner.post(login, {"email": other.email, "password": PW}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: grace})
    assert r.status_code == 429


@pytest.mark.django_db
def test_garbage_grace_does_not_bypass(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    r = owner.post(login, {"email": seeker.email, "password": PW + "-new"}, format="json",
                   REMOTE_ADDR="192.0.2.10", **{GRACE_HEADER: "x" * 43})
    assert r.status_code == 429


@pytest.mark.django_db
def test_grace_not_issued_without_completing_reset(seeker, clock):
    owner = APIClient()
    r = owner.post(reverse("auth-password-reset-confirm"),
                   {"uid": make_password_reset_uid(seeker), "token": "bad-token",
                    "password": PW + "-new"}, format="json")
    assert r.status_code == 400
    assert "login_grace" not in r.data


@pytest.mark.django_db
def test_reset_emails_one_time_login_link_that_works_cross_device(seeker, clock):
    mail.outbox.clear()
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    msgs = [m for m in mail.outbox if "sign-in link" in m.subject.lower()]
    assert len(msgs) == 1 and msgs[0].to == [seeker.email]
    found = re.search(r"/login\?one_time=([A-Za-z0-9_\-]+)", msgs[0].body)
    assert found
    token = found.group(1)
    assert token not in reset.content.decode()
    body = {"email": seeker.email, "password": PW + "-new"}
    # Wrong token: still refused.
    r = APIClient().post(login, {**body, "one_time_token": "x" * 43}, format="json",
                         REMOTE_ADDR="198.51.100.9")
    assert r.status_code == 429
    # The link never logs in without the password.
    r = APIClient().post(login, {"email": seeker.email, "password": "wrong-password-x",
                                 "one_time_token": token}, format="json", REMOTE_ADDR="198.51.100.9")
    assert r.status_code == 400
    # Single use: that attempt consumed it.
    r = APIClient().post(login, {**body, "one_time_token": token}, format="json",
                         REMOTE_ADDR="198.51.100.9")
    assert r.status_code == 429


@pytest.mark.django_db
def test_one_time_link_logs_in_with_correct_password_once(seeker, clock):
    mail.outbox.clear()
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    msg = next(m for m in mail.outbox if "sign-in link" in m.subject.lower())
    token = re.search(r"one_time=([A-Za-z0-9_\-]+)", msg.body).group(1)
    r = APIClient().post(login, {"email": seeker.email, "password": PW + "-new",
                                 "one_time_token": token}, format="json", REMOTE_ADDR="198.51.100.9")
    assert r.status_code == 200, r.content


@pytest.mark.django_db
def test_one_time_link_expires_and_is_bound_to_auth_version(seeker, clock):
    mail.outbox.clear()
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    msg = next(m for m in mail.outbox if "sign-in link" in m.subject.lower())
    token = re.search(r"one_time=([A-Za-z0-9_\-]+)", msg.body).group(1)
    backoff_key, cache = acct_throttles._account_key(seeker.email, "login_backoff")
    User.objects.filter(pk=seeker.pk).update(auth_version=seeker.auth_version + 7)
    cache.set(backoff_key, clock[0] + 300, timeout=400)
    r = APIClient().post(login, {"email": seeker.email, "password": PW + "-new",
                                 "one_time_token": token}, format="json", REMOTE_ADDR="198.51.100.9")
    assert r.status_code == 429


@pytest.mark.django_db
def test_no_raw_email_or_token_in_cache_keys(seeker, clock):
    owner, reset, login = _poll_and_reset(seeker, clock, PW + "-new")
    grace = reset.data["login_grace"]
    cache = caches["security"]
    keys = list(getattr(cache, "_cache", {}).keys())
    assert keys
    assert not any(seeker.email in k or grace in k for k in keys)


@pytest.mark.django_db
def test_cache_outage_fails_closed(seeker, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("cache down")

    monkeypatch.setattr(caches["security"].__class__, "incr", boom)
    r = APIClient().post(reverse("auth-login"), {"email": seeker.email, "password": PW}, format="json")
    assert r.status_code == 429


# ---------------------------------------------------------------------------
# PR-9.69 / NF-SEC-073: a grant is spent only on an evaluated password
# ---------------------------------------------------------------------------


def _status(client, email, password, ip, grace=None, one_time=None):
    body = {"email": email, "password": password}
    if one_time:
        body["one_time_token"] = one_time
    headers = {GRACE_HEADER: grace} if grace else {}
    return client.post(
        reverse("auth-login"), body, format="json", REMOTE_ADDR=ip, **headers
    ).status_code


def test_NFSEC073_ip_throttled_request_keeps_owner_grant(seeker, clock):
    """Ported from ``test_NEW_NFSEC073_ip_throttled_request_spends_owner_grant_open``,
    inverted: the request refused by the IP throttle must not spend the grace."""
    from apps.accounts.login_grants import peek_grant

    shared_ip = "198.51.100.7"
    attacker, owner = APIClient(), APIClient()

    def lock_account():
        for i in range(8):
            _status(attacker, seeker.email, "wrong-password-x", f"203.0.113.{i + 1}")

    lock_account()
    new_pw = PW + "-new"
    grace = _reset(owner, seeker, new_pw).data["login_grace"]
    lock_account()
    for _ in range(20):
        _status(attacker, seeker.email, "wrong-password-x", shared_ip)
    seeker.refresh_from_db()
    first = _status(owner, seeker.email, new_pw, shared_ip, grace=grace)
    assert peek_grant(seeker, "grace", grace) is True
    clock[0] += 61
    lock_account()
    second = _status(owner, seeker.email, new_pw, shared_ip, grace=grace)
    assert (first, second) == (429, 200)
    # Control: a fresh grace with no IP saturation logs in from the same IP.
    seeker.refresh_from_db()
    grace2 = _reset(owner, seeker, new_pw + "2").data["login_grace"]
    clock[0] += 61
    lock_account()
    assert _status(owner, seeker.email, new_pw + "2", shared_ip, grace=grace2) == 200


def test_peek_grant_binding_and_non_destructive(seeker, clock):
    from apps.accounts.login_grants import consume_grant, issue_grant, peek_grant

    other = User.objects.create_user(email="r4.other@audit.invalid", password=PW, role=Role.SEEKER)
    value = issue_grant(seeker, "grace")
    assert peek_grant(seeker, "grace", value) is True
    assert peek_grant(seeker, "grace", value) is True  # peeking never spends it
    assert peek_grant(other, "grace", value) is False
    assert peek_grant(seeker, "link", value) is False
    for junk in ("", None, 5, "x" * 200, "not-a-grant"):
        assert peek_grant(seeker, "grace", junk) is False
    assert consume_grant(seeker, "grace", value) is True
    assert peek_grant(seeker, "grace", value) is False
    # Old auth_version.
    value2 = issue_grant(seeker, "link")
    seeker.auth_version += 1
    seeker.save(update_fields=["auth_version"])
    assert peek_grant(seeker, "link", value2) is False
    # Expiry.
    value3 = issue_grant(seeker, "grace")
    caches["security"].clear()
    assert peek_grant(seeker, "grace", value3) is False


# ---------------------------------------------------------------------------
# PR-9.71 / NF-SEC-075: multi-day guess bound (ADR-018 amendment, (b) + (c))
# ---------------------------------------------------------------------------

# Measured with the fake clock below (recorded in ADR-018): 24 h = 26, 7 days = 32,
# 30 days = 55; the per-day figure after day 1 is at most 1 or 2.
WEEKLY_EVALUATED_BOUND = 32
MONTHLY_EVALUATED_BOUND = 55
LATER_DAY_EVALUATED_BOUND = 2


def _backoff_until(email):
    key, cache = acct_throttles._account_key(email, "login_backoff")
    return cache.get(key)


def _patient_attacker(email, clock, seconds):
    """One wrong guess whenever no window is active; jumps the clock to the window end."""
    client = APIClient()
    login = reverse("auth-login")
    end = clock[0] + seconds
    evaluated, log, ip = 0, [], 0
    while clock[0] < end:
        until = _backoff_until(email)
        if until is not None and until > clock[0]:
            clock[0] = min(until + 1, end)
            continue
        ip += 1
        code = client.post(
            login,
            {"email": email, "password": f"guess-{ip}-x"},
            format="json",
            REMOTE_ADDR=f"203.0.113.{ip % 250 + 1}",
        ).status_code
        if code == 400:
            evaluated += 1
            log.append(clock[0])
        clock[0] += 1
    return evaluated, log


@pytest.mark.django_db
def test_NFSEC075_multi_day_guess_rate_is_bounded(seeker, clock):
    start = clock[0]
    evaluated, log = _patient_attacker(seeker.email, clock, 7 * 86_400)
    per_day = [
        sum(1 for t in log if start + d * 86_400 <= t < start + (d + 1) * 86_400)
        for d in range(7)
    ]
    print("NF-SEC-075 evaluated over 7 days:", evaluated, "per day:", per_day)
    assert evaluated <= WEEKLY_EVALUATED_BOUND, evaluated
    assert all(n <= LATER_DAY_EVALUATED_BOUND for n in per_day[1:]), per_day


@pytest.mark.django_db
def test_NFSEC075_thirty_day_guess_rate_is_bounded(seeker, clock):
    evaluated, _ = _patient_attacker(seeker.email, clock, 30 * 86_400)
    print("NF-SEC-075 evaluated over 30 days:", evaluated)
    assert evaluated <= MONTHLY_EVALUATED_BOUND, evaluated


@pytest.mark.django_db
def test_NFSEC075_escalation_survives_counter_lifetime_and_clears_on_login(seeker, clock):
    _patient_attacker(seeker.email, clock, 2 * 86_400)
    cap_key, cache = acct_throttles._account_key(seeker.email, "login_cap_n")
    assert int(cache.get(cap_key) or 0) > 0
    # Owner logs in with the correct password once the window ends (no attacker traffic).
    clock[0] = _backoff_until(seeker.email) + 1
    client = APIClient()
    assert _status(client, seeker.email, PW, "192.0.2.10") == 200
    assert cache.get(cap_key) is None
    # The next failure starts from the normal back-off table: no window yet.
    assert _status(client, seeker.email, "typo-x", "192.0.2.10") == 400
    until = _backoff_until(seeker.email)
    assert until is None or until <= clock[0]


@pytest.mark.django_db
def test_NFSEC075_ceiling_refuses_passwords_without_grant_and_reset_clears(seeker, clock):
    eval_key, cache = acct_throttles._account_key(seeker.email, "login_eval30")
    cache.set(eval_key, [clock[0] - 10] * acct_throttles._LOGIN_EVAL_CEILING, timeout=86_400)
    client = APIClient()
    # Correct password is refused too while the ceiling holds.
    assert _status(client, seeker.email, PW, "192.0.2.10") == 429
    # An owner reset clears the ceiling and issues a grant.
    reset = _reset(client, seeker, PW + "-new")
    assert reset.status_code == 200
    assert cache.get(eval_key) is None
    assert _status(client, seeker.email, PW + "-new", "192.0.2.10") == 200


@pytest.mark.django_db
def test_NFSEC075_ceiling_allows_grant_backed_login(seeker, clock):
    client = APIClient()
    reset = _reset(client, seeker, PW + "-new")
    grace = reset.data["login_grace"]
    eval_key, cache = acct_throttles._account_key(seeker.email, "login_eval30")
    cache.set(eval_key, [clock[0] - 10] * acct_throttles._LOGIN_EVAL_CEILING, timeout=86_400)
    assert _status(client, seeker.email, PW + "-new", "192.0.2.10") == 429
    assert _status(client, seeker.email, PW + "-new", "192.0.2.10", grace=grace) == 200
    assert cache.get(eval_key) is None


@pytest.mark.django_db
def test_NFSEC075_ceiling_counts_only_last_30_days(seeker, clock):
    eval_key, cache = acct_throttles._account_key(seeker.email, "login_eval30")
    old = clock[0] - 31 * 86_400
    cache.set(eval_key, [old] * acct_throttles._LOGIN_EVAL_CEILING, timeout=86_400)
    assert _status(APIClient(), seeker.email, PW, "192.0.2.10") == 200
