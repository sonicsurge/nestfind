"""Race-condition test for per-account login back-off atomicity (PR-9.56 / NF-SEC-061).

Port of ``test_NFSEC061_backoff_check_then_record_race_open`` from the
2026-11-27 round-1 audit (docs/security/pre-pr10/reaudits/2026-11-27-autopilot-round-1/).

Before the fix the throttle only checks the back-off *key* (set by
``record_login_failure`` after the response is already sent); 15 concurrent
wrong-password requests all pass the check and are evaluated, returning 15×400
and 0×429.

After the atomic fix the throttle *reserves* an attempt slot with
``cache.add`` + ``cache.incr`` before the password is evaluated; requests
beyond the first four are blocked (count ≥ 5 → 30 s back-off).  The ported
test asserts the fixed behaviour: ``count(400) ≤ 5`` and ``count(429) ≥ 10``.

Note: the shared security cache must provide an atomic ``INCR`` (Redis in
production, ADR-010).  Django's ``LocMemCache`` has a get-then-set race for
concurrent threads; the live-server HTTP overhead (parsing, middleware,
DB queries via the ORM) naturally staggers the 15 request-handler threads
enough for the test to be reliable in CI.  An independent re-test with Redis
on the QEMU rehearsal VM is required before closing NF-SEC-061 (see ticket
PR-9.56 and ADR-006).
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest
from django.core.cache import caches
from django.urls import reverse

from apps.accounts.models import Role, User

_WRONG_PW = "wrong-password-nfsec061"
_EMAIL = "race.nfsec061@audit.invalid"


def _clear_caches() -> None:
    for cache in caches.all():
        try:
            cache.clear()
        except Exception:
            pass


@pytest.mark.django_db(transaction=True)
def test_NFSEC061_backoff_check_then_record_race_open(live_server):
    """15 concurrent wrong-password logins must produce ≤5 ×400 and ≥10 ×429.

    Before the fix: all 15 return 400 (the race window is wide open).
    After the atomic fix: at most 4–5 return 400; the rest hit the back-off
    and return 429.
    """
    _clear_caches()
    try:
        User.objects.create_user(email=_EMAIL, password="CorrectSecret!42", role=Role.SEEKER)

        url = live_server.url + reverse("auth-login")
        statuses: list[int] = []
        lock = threading.Lock()
        barrier = threading.Barrier(15)

        def attempt():
            body = json.dumps({"email": _EMAIL, "password": _WRONG_PW}).encode()
            req = urllib.request.Request(
                url,
                data=body,
                headers={"Content-Type": "application/json"},
            )
            # Release all 15 threads simultaneously to maximise the race window.
            barrier.wait()
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    code = resp.status
            except urllib.error.HTTPError as exc:
                code = exc.code
            with lock:
                statuses.append(code)

        threads = [threading.Thread(target=attempt) for _ in range(15)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert len(statuses) == 15, f"Not all threads completed: {statuses}"
        count_400 = statuses.count(400)
        count_429 = statuses.count(429)
        print(
            f"[NF-SEC-061] concurrent attempts: {count_400}×400 (password evaluated), "
            f"{count_429}×429 (throttled)"
        )

        assert count_400 <= 5, (
            f"Expected ≤5 passwords evaluated (atomic throttle allows at most 4); "
            f"got {count_400}×400 and {count_429}×429. "
            "Before the fix this returns 15×400 (all pass the check before any failure "
            "is recorded — the check-then-record race, NF-SEC-061)."
        )
        assert count_429 >= 10, (
            f"Expected ≥10 ×429 (back-off must trigger before the 15th attempt); "
            f"got {count_429}×429 and {count_400}×400."
        )
    finally:
        _clear_caches()
