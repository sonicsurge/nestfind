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
    GrantParty,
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
    """Issue through the staff API; returns (seeker_row, scout_row)."""
    r = w["staff_client"].post(
        reverse("admin-listing-disclosure-grants", args=[w["listing"].id]),
        {"seeker_id": str(w["seeker"].id), "assigned_scout_id": str(scout.id),
         "scheduled_for": "2030-01-01T10:00:00Z"}, format="json",
    )
    assert r.status_code == 201, r.content
    assert isinstance(r.data, list) and len(r.data) == 2
    rows = [ListingDisclosureGrant.objects.get(pk=item["id"]) for item in r.data]
    assert [row.party for row in rows] == [GrantParty.SEEKER, GrantParty.SCOUT]
    return rows[0], rows[1]


def _contact(user, w):
    return _login(user).get(reverse("public-listings-contact", args=[w["listing"].id]))


def _reassign(w, scout):
    r = w["staff_client"].post(
        reverse("admin-brief-assign-scout", args=[w["brief"].id]),
        {"scout_id": str(scout.id)}, format="json",
    )
    assert r.status_code == 200, r.content


def test_reassigned_scout_loses_contact_and_exact_pin_seeker_keeps_it(world):
    w = world
    seeker_row, scout_row = _grant(w, w["s1"])
    assert _contact(w["s1"], w).status_code == 200
    _reassign(w, w["s2"])
    after = _contact(w["s1"], w)
    assert after.status_code == 403
    assert PHONE not in after.content.decode()
    detail = _login(w["s1"]).get(reverse("public-listings-detail", args=[w["listing"].id]))
    assert detail.status_code == 200
    assert detail.data["pin_precision"] != "exact"
    seeker_after = _contact(w["seeker"], w)
    assert seeker_after.status_code == 200
    assert PHONE in seeker_after.content.decode()
    seeker_row.refresh_from_db()
    scout_row.refresh_from_db()
    assert seeker_row.revoked_at is None
    assert scout_row.revoked_at is not None
    assert scout_row.revoked_by_id == w["staff"].id
    assert scout_row.revocation_reason == "System: scout reassigned."
    staff_list = w["staff_client"].get(
        reverse("admin-listing-disclosure-grants", args=[w["listing"].id])
    )
    assert staff_list.status_code == 200
    assert "System: scout reassigned." in json.dumps(staff_list.data, default=str)


def test_issue_creates_pair_with_shared_pair_id_and_expiry(world):
    seeker_row, scout_row = _grant(world, world["s1"])
    assert ListingDisclosureGrant.objects.filter(listing=world["listing"]).count() == 2
    assert seeker_row.pair_id == scout_row.pair_id
    assert seeker_row.expires_at == scout_row.expires_at
    assert seeker_row.seeker_id == scout_row.seeker_id == world["seeker"].id
    assert seeker_row.assigned_scout_id == scout_row.assigned_scout_id == world["s1"].id
    listed = world["staff_client"].get(
        reverse("admin-listing-disclosure-grants", args=[world["listing"].id])
    ).data
    assert {row["party"] for row in listed} == {"seeker", "scout"}
    assert {row["pair_id"] for row in listed} == {str(seeker_row.pair_id)}


def test_new_scout_needs_new_grant(world):
    w = world
    _grant(w, w["s1"])
    _reassign(w, w["s2"])
    assert _contact(w["seeker"], w).status_code == 200
    assert _contact(w["s2"], w).status_code == 403
    _grant(w, w["s2"])
    assert _contact(w["s2"], w).status_code == 200
    assert _contact(w["s1"], w).status_code == 403


def test_scout_contact_read_is_logged_against_scout_row(world):
    w = world
    _, scout_row = _grant(w, w["s1"])
    assert _contact(w["s1"], w).status_code == 200
    event = w["listing"].disclosure_access_events.filter(actor=w["s1"]).latest("created_at")
    assert event.grant_id == scout_row.id


def test_scout_on_another_brief_of_same_client_keeps_scout_row(world):
    w = world
    other = ScoutBrief.objects.create(
        client=w["seeker"], budget_min_ksh=1, budget_max_ksh=2, preferred_areas="y",
        current_stage=ScoutStage.BRIEF,
    )
    assert w["staff_client"].post(
        reverse("admin-brief-assign-scout", args=[other.id]),
        {"scout_id": str(w["s1"].id)}, format="json",
    ).status_code == 200
    _, scout_row = _grant(w, w["s1"])
    _reassign(w, w["s2"])
    scout_row.refresh_from_db()
    assert scout_row.revoked_at is None
    assert _contact(w["s1"], w).status_code == 200


def test_manual_revoke_is_per_row(world):
    w = world
    seeker_row, scout_row = _grant(w, w["s1"])
    url = reverse("admin-listing-disclosure-grant-revoke", args=[w["listing"].id, scout_row.id])
    assert w["staff_client"].post(url, {"reason": "Scout misconduct"}, format="json").status_code == 200
    assert _contact(w["s1"], w).status_code == 403
    assert _contact(w["seeker"], w).status_code == 200
    url = reverse("admin-listing-disclosure-grant-revoke", args=[w["listing"].id, seeker_row.id])
    assert w["staff_client"].post(url, {"reason": "Seeker withdrew"}, format="json").status_code == 200
    assert _contact(w["seeker"], w).status_code == 403


def test_manual_revoke_of_seeker_row_leaves_scout_row_active(world):
    w = world
    seeker_row, scout_row = _grant(w, w["s1"])
    url = reverse("admin-listing-disclosure-grant-revoke", args=[w["listing"].id, seeker_row.id])
    assert w["staff_client"].post(url, {"reason": "Seeker withdrew"}, format="json").status_code == 200
    assert _contact(w["seeker"], w).status_code == 403
    assert _contact(w["s1"], w).status_code == 200
    scout_row.refresh_from_db()
    assert scout_row.revoked_at is None


def test_erasure_revokes_scout_rows_only(world):
    w = world
    seeker_row, scout_row = _grant(w, w["s1"])
    erase_account(w["s1"])
    seeker_row.refresh_from_db()
    scout_row.refresh_from_db()
    assert scout_row.revoked_at is not None
    assert scout_row.revoked_by_id is None
    assert scout_row.revocation_reason == "System: scout account erased."
    assert seeker_row.revoked_at is None
    assert _contact(w["seeker"], w).status_code == 200


def test_restore_replay_revokes_scout_rows_again(world, tmp_path):
    w = world
    erase_account(w["s1"])
    ledger = export_tombstone_ledger()
    ErasureTombstone.objects.all().delete()
    User.objects.filter(pk=w["s1"].pk).update(is_active=True, role=Role.SCOUT)
    seeker_row, scout_row = _grant_orm(w)
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(ledger))
    call_command(
        "reconcile_restored_lifecycle", ledger=str(path), restore_run_id="r975",
        confirm_restore_reconciliation=True,
    )
    seeker_row.refresh_from_db()
    scout_row.refresh_from_db()
    assert scout_row.revoked_at is not None
    assert scout_row.revocation_reason == "System: scout account erased."
    assert seeker_row.revoked_at is None


def _grant_orm(w):
    now = timezone.now()
    common = dict(
        listing=w["listing"], seeker=w["seeker"], assigned_scout=w["s1"],
        issued_by=w["staff"], scheduled_for=now, expires_at=now + timedelta(days=7),
    )
    seeker_row = ListingDisclosureGrant.objects.create(**common)
    scout_row = ListingDisclosureGrant.objects.create(
        **common, party=GrantParty.SCOUT, pair_id=seeker_row.pair_id
    )
    return seeker_row, scout_row


def test_role_change_refused_at_read_time_seeker_keeps_access(world):
    w = world
    _, scout_row = _grant(w, w["s1"])
    s1 = w["s1"]
    client = _login(s1)
    User.objects.filter(pk=s1.pk).update(role=Role.SEEKER)
    assert client.get(
        reverse("public-listings-contact", args=[w["listing"].id])
    ).status_code == 403
    scout_row.refresh_from_db()
    assert scout_row.revoked_at is None
    assert _contact(w["seeker"], w).status_code == 200


def test_inactive_scout_refused_at_read_time_seeker_keeps_access(world):
    w = world
    _, scout_row = _grant(w, w["s1"])
    User.objects.filter(pk=w["s1"].pk).update(is_active=False)
    from apps.listings.services import active_disclosure_grant

    s1 = User.objects.get(pk=w["s1"].pk)
    assert active_disclosure_grant(s1, w["listing"]) is None
    scout_row.refresh_from_db()
    assert scout_row.revoked_at is None
    assert _contact(w["seeker"], w).status_code == 200
