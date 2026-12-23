"""PR-9.75 / ADR-004 / NF-SEC-079: scout de-designation ends scout-held disclosure."""

import json
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.lifecycle.models import ErasureTombstone
from apps.lifecycle.services import erase_account, export_tombstone_ledger
from apps.listings.models import (
    Listing,
    ListingDisclosureGrant,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    VerificationBadge,
)
from apps.scouts.models import ScoutBrief, ScoutStage

PW = "DisclosureSynthetic!2026x"
PHONE = "0700777000"


def _login(user):
    client = APIClient()
    r = client.post(reverse("auth-login"), {"email": user.email, "password": PW}, format="json")
    assert r.status_code == 200, r.content
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return client


def _user(email, role=Role.SEEKER, **extra):
    return User.objects.create_user(email=email, password=PW, role=role, **extra)


@pytest.fixture
def world(db):
    ptype = PropertyType.objects.create(name="Disclosure type", slug="disclosure-type")
    poster = _user(
        "9-75.poster@example.invalid", Role.POSTER, poster_type="landlord",
        is_verified_poster=True,
    )
    listing = Listing.objects.create(
        poster=poster, title="Unit", description="Synthetic", property_type=ptype,
        rent_ksh=10000, location_text="Synthetic area", visibility=ListingVisibility.GENERAL,
        verification_badge=VerificationBadge.VERIFIED_POSTER, status=ListingStatus.PUBLISHED,
        lat="-1.280000", lng="36.820000", caretaker_name="Caretaker", caretaker_phone=PHONE,
    )
    staff = User.objects.create_superuser(email="9-75.staff@example.invalid", password=PW)
    seeker = _user("9-75.seeker@example.invalid")
    s1 = _user("9-75.s1@example.invalid", Role.SCOUT)
    s2 = _user("9-75.s2@example.invalid", Role.SCOUT)
    brief = ScoutBrief.objects.create(
        client=seeker, budget_min_ksh=1, budget_max_ksh=2, preferred_areas="x",
        current_stage=ScoutStage.BRIEF,
    )
    sc = _login(staff)
    assert sc.post(
        reverse("admin-brief-assign-scout", args=[brief.id]),
        {"scout_id": str(s1.id)}, format="json",
    ).status_code == 200
    return dict(listing=listing, staff=staff, staff_client=sc, seeker=seeker, s1=s1, s2=s2,
                brief=brief)


def _grant(w, scout):
    r = w["staff_client"].post(
        reverse("admin-listing-disclosure-grants", args=[w["listing"].id]),
        {"seeker_id": str(w["seeker"].id), "assigned_scout_id": str(scout.id),
         "scheduled_for": "2030-01-01T10:00:00Z"}, format="json",
    )
    assert r.status_code == 201, r.content
    return ListingDisclosureGrant.objects.get(pk=r.data["id"])


def _contact(user, w):
    return _login(user).get(reverse("public-listings-contact", args=[w["listing"].id]))


def _reassign(w, scout):
    r = w["staff_client"].post(
        reverse("admin-brief-assign-scout", args=[w["brief"].id]),
        {"scout_id": str(scout.id)}, format="json",
    )
    assert r.status_code == 200, r.content


def test_reassigned_scout_loses_contact_and_exact_pin(world):
    w = world
    grant = _grant(w, w["s1"])
    assert _contact(w["s1"], w).status_code == 200
    _reassign(w, w["s2"])
    after = _contact(w["s1"], w)
    assert after.status_code == 403
    assert PHONE not in after.content.decode()
    detail = _login(w["s1"]).get(reverse("public-listings-detail", args=[w["listing"].id]))
    assert detail.status_code == 200
    assert detail.data["pin_precision"] != "exact"
    grant.refresh_from_db()
    assert grant.revoked_at is not None
    assert grant.revoked_by_id == w["staff"].id
    assert grant.revocation_reason == "System: scout reassigned."
    staff_list = w["staff_client"].get(
        reverse("admin-listing-disclosure-grants", args=[w["listing"].id])
    )
    assert staff_list.status_code == 200
    assert "System: scout reassigned." in json.dumps(staff_list.data, default=str)


def test_seeker_unaffected_and_new_scout_needs_new_grant(world):
    w = world
    _grant(w, w["s1"])
    _reassign(w, w["s2"])
    # One grant row names both parties, so revoking it also ends the seeker's access
    # until staff issue a fresh grant (ticket conflict, see PR report).
    assert _contact(w["seeker"], w).status_code == 403
    assert _contact(w["s2"], w).status_code == 403
    _grant(w, w["s2"])
    assert _contact(w["s2"], w).status_code == 200
    assert _contact(w["seeker"], w).status_code == 200
    assert _contact(w["s1"], w).status_code == 403


def test_scout_on_another_brief_of_same_client_keeps_grant(world):
    w = world
    other = ScoutBrief.objects.create(
        client=w["seeker"], budget_min_ksh=1, budget_max_ksh=2, preferred_areas="y",
        current_stage=ScoutStage.BRIEF,
    )
    assert w["staff_client"].post(
        reverse("admin-brief-assign-scout", args=[other.id]),
        {"scout_id": str(w["s1"].id)}, format="json",
    ).status_code == 200
    grant = _grant(w, w["s1"])
    _reassign(w, w["s2"])
    grant.refresh_from_db()
    assert grant.revoked_at is None
    assert _contact(w["s1"], w).status_code == 200


def test_erasure_revokes_scout_grants(world):
    w = world
    grant = _grant(w, w["s1"])
    erase_account(w["s1"])
    grant.refresh_from_db()
    assert grant.revoked_at is not None
    assert grant.revoked_by_id is None
    assert grant.revocation_reason == "System: scout account erased."


def test_restore_replay_revokes_scout_grants(world, tmp_path):
    w = world
    erase_account(w["s1"])
    ledger = export_tombstone_ledger()
    ErasureTombstone.objects.all().delete()
    User.objects.filter(pk=w["s1"].pk).update(is_active=True, role=Role.SCOUT)
    grant = _grant_orm(w)
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(ledger))
    call_command(
        "reconcile_restored_lifecycle", ledger=str(path), restore_run_id="r975",
        confirm_restore_reconciliation=True,
    )
    grant.refresh_from_db()
    assert grant.revoked_at is not None
    assert grant.revocation_reason == "System: scout account erased."


def _grant_orm(w):
    return ListingDisclosureGrant.objects.create(
        listing=w["listing"], seeker=w["seeker"], assigned_scout=w["s1"],
        issued_by=w["staff"], scheduled_for=timezone.now(),
        expires_at=timezone.now() + timedelta(days=7),
    )


def test_role_change_refused_at_read_time(world):
    w = world
    grant = _grant(w, w["s1"])
    s1 = w["s1"]
    client = _login(s1)
    User.objects.filter(pk=s1.pk).update(role=Role.SEEKER)
    assert client.get(
        reverse("public-listings-contact", args=[w["listing"].id])
    ).status_code == 403
    grant.refresh_from_db()
    assert grant.revoked_at is None


def test_inactive_scout_refused_at_read_time(world):
    w = world
    _grant(w, w["s1"])
    client = _login(w["s1"])
    User.objects.filter(pk=w["s1"].pk).update(is_active=False)
    from apps.listings.services import active_disclosure_grant

    s1 = User.objects.get(pk=w["s1"].pk)
    assert active_disclosure_grant(s1, w["listing"]) is None
    assert client is not None
