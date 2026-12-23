"""Login cap staff signal (PR-9.67 / NF-SEC-071, ADR-018 question 3).

Ported from the 2026-12-23 autopilot round-4 audit
(``test_NFSEC071_cap_signal_is_log_only_open``) with the insecure assertions
inverted: a capped account is visible to staff through an admin API, and the
``nestfind.auth`` logger has its own handler using ``SensitiveJSONFormatter``.
"""

from __future__ import annotations

import json
import logging
import re

import pytest
from django.core.cache import caches
from django.urls import get_resolver, reverse
from rest_framework.test import APIClient

from apps.accounts import throttles as acct_throttles
from apps.accounts.models import Role, User
from apps.core.middleware import SensitiveJSONFormatter

PW = "AuditSynthetic!2026-12-23-r4"
BAD = "wrong-password-x"
START = 1_900_000_000.0


@pytest.fixture(autouse=True)
def _clear_caches():
    for cache in caches.all():
        cache.clear()
    acct_throttles._cap_failure_logged = False
    acct_throttles._cap_index_full_logged = False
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
    return User.objects.create_user(
        email="r4.seeker@audit.invalid", password=PW, role=Role.SEEKER
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(email="r4.staff@audit.invalid", password=PW)


def _auth(user) -> APIClient:
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": user.email, "password": PW}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


def _drive_to_cap(email: str, clock, attempts: int = 22) -> None:
    c = APIClient()
    for _ in range(attempts):
        c.post(reverse("auth-login"), {"email": email, "password": BAD}, format="json")
        clock[0] += 1000


def _prefix(email: str) -> str:
    key, _ = acct_throttles._account_key(email, "login_fail")
    return key.split(":", 1)[1][:8]


def _attach(caplog) -> None:
    caplog.set_level(logging.WARNING, logger="nestfind.auth")
    # With propagate=False the root-attached caplog handler no longer sees
    # these records; attach it to the logger itself.
    logging.getLogger("nestfind.auth").addHandler(caplog.handler)


def _detach(caplog) -> None:
    logging.getLogger("nestfind.auth").removeHandler(caplog.handler)


@pytest.mark.django_db
def test_NFSEC071_cap_signal_reaches_staff_closed(seeker, staff, clock, caplog):
    _attach(caplog)
    try:
        _drive_to_cap(seeker.email, clock)
    finally:
        _detach(caplog)
    cap_records = [r for r in caplog.records if "login_account_at_cap" in r.getMessage()]
    # Controls kept from the audit test.
    assert cap_records and all(seeker.email not in r.getMessage() for r in caplog.records)
    # The staff route now exists.
    names = [n for n in get_resolver().reverse_dict.keys() if isinstance(n, str)]
    assert [n for n in names if re.search(r"lock|backoff|at.cap|login.caps?|throttle", n)]
    assert "admin-security-login-caps" in names
    # Staff see one entry whose prefix matches the log line, with no email.
    clock[0] = START  # keep staff login outside any back-off of the seeker account
    admin = _auth(staff)
    r = admin.get(reverse("admin-security-login-caps"))
    assert r.status_code == 200, r.content
    results = r.json()["results"]
    assert len(results) == 1
    entry = results[0]
    assert set(entry) == {"key_prefix", "first_seen", "last_seen", "count", "backoff_s",
                     "window_ends_at", "registered", "expires_at"}
    assert any(f"key_prefix={entry['key_prefix']}" in rec.getMessage() for rec in cap_records)
    assert entry["key_prefix"] == _prefix(seeker.email)
    # PR-9.68 (A-b): the cap window doubles per re-arm, so it is 900 s or more.
    assert entry["backoff_s"] >= 900 and entry["count"] >= 20
    assert seeker.email not in r.content.decode()
    assert r["Cache-Control"] == "private, no-store"
    # The effective handler uses the redacting JSON formatter.
    handlers = logging.getLogger("nestfind.auth").handlers
    assert any(isinstance(h.formatter, SensitiveJSONFormatter) for h in handlers)
    assert logging.getLogger("nestfind.auth").propagate is False


def test_cap_log_line_is_json_through_handler(caplog):
    handler = next(
        h
        for h in logging.getLogger("nestfind.auth").handlers
        if isinstance(h.formatter, SensitiveJSONFormatter)
    )
    record = logging.LogRecord(
        "nestfind.auth", logging.WARNING, __file__, 1,
        "login_account_at_cap key_prefix=%s count=%d backoff_s=%d", ("a1b2c3d4", 21, 900), None,
    )
    line = json.loads(handler.format(record))
    assert line["logger"] == "nestfind.auth" and "login_account_at_cap" in line["message"]


def test_production_settings_inherit_nestfind_auth_logger():
    from pathlib import Path

    from config import settings as base

    spec = base.LOGGING["loggers"]["nestfind.auth"]
    assert spec["handlers"] == ["console"] and spec["level"] == "INFO" and spec["propagate"] is False
    # production_settings does `from .settings import *` and must not redefine LOGGING.
    src = (Path(base.__file__).parent / "production_settings.py").read_text()
    assert not re.search(r"^LOGGING\s*=", src, re.M)


ROLES = [Role.SEEKER, Role.STUDENT, Role.POSTER, Role.SCOUT]


@pytest.mark.django_db
@pytest.mark.parametrize("name,method", [
    ("admin-security-login-caps", "get"),
    ("admin-security-login-caps-lookup", "post"),
])
def test_role_matrix(name, method, staff):
    url = reverse(name)
    anon = APIClient()
    kwargs = {"data": {"email": "x@audit.invalid"}, "format": "json"} if method == "post" else {}
    assert getattr(anon, method)(url, **kwargs).status_code == 401
    for i, role in enumerate(ROLES):
        extra = {"poster_type": "landlord"} if role == Role.POSTER else {}
        user = User.objects.create_user(
            email=f"r4.{role}.{i}@audit.invalid", password=PW, role=role, **extra
        )
        assert getattr(_auth(user), method)(url, **kwargs).status_code == 403, role
    assert getattr(_auth(staff), method)(url, **kwargs).status_code == 200


@pytest.mark.django_db
def test_lookup_same_shape_registered_and_unregistered(seeker, staff, clock):
    _drive_to_cap(seeker.email, clock)
    clock[0] = START
    admin = _auth(staff)
    url = reverse("admin-security-login-caps-lookup")
    reg = admin.post(url, {"email": seeker.email.upper()}, format="json")
    unreg = admin.post(url, {"email": "nobody.here@audit.invalid"}, format="json")
    assert reg.status_code == unreg.status_code == 200
    assert set(reg.json()) == set(unreg.json()) == {"key_prefix", "at_cap"}
    assert reg.json() == {"key_prefix": _prefix(seeker.email), "at_cap": True}
    assert unreg.json()["at_cap"] is False
    assert re.fullmatch(r"[0-9a-f]{8}", unreg.json()["key_prefix"])
    assert admin.post(url, {"email": "not-an-email"}, format="json").status_code == 400
    assert admin.post(url, {}, format="json").status_code == 400
    assert admin.get(url).status_code == 405


@pytest.mark.django_db
def test_lookup_email_never_logged(seeker, staff, clock, caplog):
    admin = _auth(staff)
    caplog.set_level(logging.DEBUG)
    logging.getLogger("nestfind.auth").addHandler(caplog.handler)
    try:
        admin.post(
            reverse("admin-security-login-caps-lookup"),
            {"email": "secret.lookup@audit.invalid"}, format="json",
        )
    finally:
        logging.getLogger("nestfind.auth").removeHandler(caplog.handler)
    assert all("secret.lookup" not in r.getMessage() for r in caplog.records)


@pytest.mark.django_db
def test_empty_state(staff):
    r = _auth(staff).get(reverse("admin-security-login-caps"))
    assert r.status_code == 200 and r.json() == {"results": []}


@pytest.mark.django_db
def test_entry_expires_with_counter(seeker, staff, clock):
    _drive_to_cap(seeker.email, clock, attempts=21)
    clock[0] = START
    admin = _auth(staff)
    assert len(admin.get(reverse("admin-security-login-caps")).json()["results"]) == 1
    clock[0] = START + 86_400 * 3
    assert admin.get(reverse("admin-security-login-caps")).json() == {"results": []}


@pytest.mark.django_db
def test_entry_cleared_by_successful_login_and_reset(seeker, clock):
    cache = caches["security"]
    acct_throttles._record_cap_entry(seeker.email, 21, 900)
    assert acct_throttles.list_cap_entries()
    acct_throttles.reset_login_counter(seeker.email)
    assert acct_throttles.list_cap_entries() == []
    # Successful login path.
    acct_throttles._record_cap_entry(seeker.email, 21, 900)
    r = APIClient().post(reverse("auth-login"), {"email": seeker.email, "password": PW}, format="json")
    assert r.status_code == 200
    assert acct_throttles.list_cap_entries() == []
    assert cache is not None


@pytest.mark.django_db
def test_index_bounded_to_200_evicting_oldest(clock):
    for i in range(205):
        clock[0] = START + i
        acct_throttles._record_cap_entry(f"user{i}@audit.invalid", 21, 900)
    entries = acct_throttles.list_cap_entries()
    assert len(entries) == 200
    kept = {e["key_prefix"] for e in entries}
    for i in range(5):
        assert _prefix(f"user{i}@audit.invalid") not in kept
    assert _prefix("user204@audit.invalid") in kept


@pytest.mark.django_db
def test_cache_failure_in_cap_record_does_not_change_decision(seeker, clock, monkeypatch, caplog):
    def boom(*a, **k):
        raise RuntimeError("cache down")

    monkeypatch.setattr(acct_throttles, "_record_cap_entry_unsafe", boom)
    caplog.set_level(logging.WARNING, logger="nestfind.auth")
    logging.getLogger("nestfind.auth").addHandler(caplog.handler)
    try:
        c = APIClient()
        statuses = []
        for _ in range(23):
            statuses.append(
                c.post(reverse("auth-login"), {"email": seeker.email, "password": BAD}, format="json").status_code
            )
            # PR-9.68 (A-b): cap windows escalate, so wait out whatever window is armed.
            backoff_key, cache = acct_throttles._account_key(seeker.email, "login_backoff")
            clock[0] = max(clock[0] + 1000, (cache.get(backoff_key) or 0) + 1)
    finally:
        logging.getLogger("nestfind.auth").removeHandler(caplog.handler)
    assert set(statuses) == {400}  # throttle decisions unchanged: each spaced attempt evaluated
    assert len([r for r in caplog.records if "login_cap_record_failed" in r.getMessage()]) == 1
    assert [r for r in caplog.records if "login_account_at_cap" in r.getMessage()]


# ---------------------------------------------------------------------------
# PR-9.70 / NF-SEC-074 -- the staff signal reads live lockout state.
# Ported from test_autopilot_round5.py (round 5) with the open assertions inverted.
# ---------------------------------------------------------------------------


def _login_status(client, email, password, ip):
    return client.post(
        reverse("auth-login"), {"email": email, "password": password},
        format="json", REMOTE_ADDR=ip,
    ).status_code


def _backoff_until(email):
    key, cache = acct_throttles._account_key(email, "login_backoff")
    return cache.get(key)


def _patient_attacker(email, clock, seconds):
    """One wrong guess whenever no window is active; jumps the clock to the window end."""
    client = APIClient()
    end = clock[0] + seconds
    ip = 0
    while clock[0] < end:
        until = _backoff_until(email)
        if until is not None and until > clock[0]:
            clock[0] = min(until + 1, end)
            continue
        ip += 1
        _login_status(client, email, f"guess-{ip}-x", f"203.0.113.{ip % 250 + 1}")
        clock[0] += 1


def _staff_client(staff) -> APIClient:
    c = APIClient()
    c.force_authenticate(staff)
    return c


@pytest.mark.django_db
def test_NEW_NFSEC074_staff_record_expires_while_account_still_locked_closed(seeker, staff, clock):
    _patient_attacker(seeker.email, clock, 86_400 + 3_600)  # 25 h
    until = _backoff_until(seeker.email)
    prefix = _prefix(seeker.email)
    s_client = _staff_client(staff)
    rows = s_client.get(reverse("admin-security-login-caps")).data["results"]
    lk = s_client.post(
        reverse("admin-security-login-caps-lookup"), {"email": seeker.email}, format="json"
    ).data
    owner = _login_status(APIClient(), seeker.email, PW, "192.0.2.10")
    assert until and until > clock[0]
    assert owner == 429
    row = next(r for r in rows if r["key_prefix"] == prefix)
    assert row["window_ends_at"] == acct_throttles._iso(until)
    assert row["registered"] is True
    assert lk["at_cap"] is True


@pytest.mark.django_db
def test_NEW_NFSEC074_cap_index_flushed_by_bogus_emails_closed(seeker, staff, clock, settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
    sec = caches[getattr(settings, "SECURITY_CACHE_ALIAS", "security")]
    old_max = getattr(sec, "_max_entries", None)
    sec._max_entries = 1_000_000
    try:
        c = APIClient()
        ipn = [0]

        def hit(email):
            ipn[0] += 1
            n = ipn[0]
            c.post(
                reverse("auth-login"), {"email": email, "password": BAD}, format="json",
                REMOTE_ADDR=f"10.{(n >> 16) & 255}.{(n >> 8) & 255}.{n & 255}",
            )

        _patient_attacker(seeker.email, clock, 5 * 3600)
        assert acct_throttles.lookup_cap(seeker.email)[1] is True
        bogus = [f"r5.bogus{i}@audit.invalid" for i in range(200)]
        for _ in range(20):
            for e in bogus:
                hit(e)
            clock[0] += 400
        s_client = _staff_client(staff)
        rows = s_client.get(reverse("admin-security-login-caps")).data["results"]
        lk = s_client.post(
            reverse("admin-security-login-caps-lookup"), {"email": seeker.email}, format="json"
        ).data
        still_locked_s = (_backoff_until(seeker.email) or 0) - clock[0]
        owner = _login_status(APIClient(), seeker.email, PW, "192.0.2.10")
    finally:
        sec._max_entries = old_max
    assert still_locked_s > 0 and owner == 429
    by_prefix = {r["key_prefix"]: r for r in rows}
    assert _prefix(seeker.email) in by_prefix
    assert lk["at_cap"] is True
    assert len(rows) == 200
    others = [r for p, r in by_prefix.items() if p != _prefix(seeker.email)]
    assert others and all(r["registered"] is False for r in others)
    assert by_prefix[_prefix(seeker.email)]["registered"] is True


@pytest.mark.django_db
def test_window_end_expiry(seeker, staff, clock):
    _drive_to_cap(seeker.email, clock, attempts=21)
    until = _backoff_until(seeker.email)
    assert until and acct_throttles.lookup_cap(seeker.email)[1] is True
    clock[0] = until + 1  # window over, no re-arm
    assert acct_throttles.lookup_cap(seeker.email)[1] is False
    # The entry stays listed until expires_at, then leaves the list.
    rows = acct_throttles.list_cap_entries()
    assert len(rows) == 1
    clock[0] = START + 86_400 * 4
    assert acct_throttles.list_cap_entries() == []


@pytest.mark.django_db
def test_lookup_false_below_cap_even_with_window(seeker, clock):
    for _ in range(6):  # 30 s window, below the cap
        APIClient().post(reverse("auth-login"), {"email": seeker.email, "password": BAD}, format="json")
    assert _backoff_until(seeker.email) > clock[0]
    assert acct_throttles.lookup_cap(seeker.email)[1] is False


@pytest.mark.django_db
def test_entry_outlives_24h_when_window_runs_past(clock):
    acct_throttles._record_cap_entry("late@audit.invalid", 21, 86_400, START + 86_400 + 7_000)
    clock[0] = START + 86_400 + 5_000
    (row,) = acct_throttles.list_cap_entries()
    assert row["expires_at"] == row["window_ends_at"]
    clock[0] = START + 86_400 + 7_001
    assert acct_throttles.list_cap_entries() == []


@pytest.mark.django_db
def test_eviction_order_ended_then_unregistered_then_oldest(seeker, clock, monkeypatch):
    registered = {_prefix(seeker.email)}
    monkeypatch.setattr(
        acct_throttles, "_is_registered",
        lambda email: _prefix(email) in registered,
    )
    # Registered live entry with the OLDEST last_seen.
    acct_throttles._record_cap_entry(seeker.email, 21, 86_400, START + 86_400)
    # 198 unregistered live entries, then one ended-window entry.
    for i in range(198):
        clock[0] = START + 10 + i
        acct_throttles._record_cap_entry(f"live{i}@audit.invalid", 21, 900, clock[0] + 5_000)
    clock[0] = START + 300
    acct_throttles._record_cap_entry("ended@audit.invalid", 21, 900, START + 301)
    clock[0] = START + 400  # "ended" window is over, all others live
    acct_throttles._record_cap_entry("new@audit.invalid", 21, 900, clock[0] + 5_000)
    kept = {e["key_prefix"] for e in acct_throttles.list_cap_entries()}
    assert _prefix("ended@audit.invalid") not in kept  # ended window dropped first
    assert _prefix(seeker.email) in kept
    clock[0] = START + 401
    acct_throttles._record_cap_entry("new2@audit.invalid", 21, 900, clock[0] + 5_000)
    kept = {e["key_prefix"] for e in acct_throttles.list_cap_entries()}
    # Unregistered goes before the older registered one; oldest unregistered first.
    assert _prefix(seeker.email) in kept
    assert _prefix("live0@audit.invalid") not in kept
    assert _prefix("live1@audit.invalid") in kept


@pytest.mark.django_db
def test_live_eviction_logged_once(clock, monkeypatch, caplog):
    monkeypatch.setattr(acct_throttles, "_is_registered", lambda email: False)
    caplog.set_level(logging.WARNING, logger="nestfind.auth")
    logging.getLogger("nestfind.auth").addHandler(caplog.handler)
    try:
        for i in range(203):
            clock[0] = START + i
            acct_throttles._record_cap_entry(f"u{i}@audit.invalid", 21, 900, START + 10_000)
    finally:
        logging.getLogger("nestfind.auth").removeHandler(caplog.handler)
    assert len([r for r in caplog.records if "login_cap_index_full" in r.getMessage()]) == 1


@pytest.mark.django_db
def test_concurrent_caps_keep_every_entry(clock, monkeypatch):
    import threading

    monkeypatch.setattr(acct_throttles, "_is_registered", lambda email: False)
    failures = []

    def worker(i):
        try:
            acct_throttles._record_cap_entry_unsafe(f"race{i}@audit.invalid", 21, 900)
        except Exception as exc:  # pragma: no cover
            failures.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not failures
    assert len(acct_throttles.list_cap_entries()) == 50
