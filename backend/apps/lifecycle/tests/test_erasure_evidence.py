"""PR-9.40 / ADR-017: erasure keeps trust-and-safety and finance evidence."""

from datetime import timedelta

import pytest
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.lifecycle.models import ErasureTombstone, LegalHold
from apps.lifecycle.services import subject_digest
from apps.listings.models import (
    Listing,
    ListingModerationEvent,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    Report,
    ReportEnforcementEvent,
    ReportReason,
    ReportStatus,
    VerificationBadge,
)
from apps.listings.services import approve_listing, resolve_report
from apps.scouts.models import (
    ScoutAuditEvent,
    ScoutBrief,
    ScoutStage,
    ViewingRecord,
    ViewingStatus,
)

PW = "ErasureSynthetic!2026x"


@pytest.fixture
def ptype(db):
    return PropertyType.objects.create(name="EvType", slug="ev-type", is_system=True)


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="ev.poster@invalid.test",
        password=PW,
        phone="+254700000001",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="ev.seeker@invalid.test", password=PW, phone="+254700000002", role=Role.SEEKER
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(email="ev.staff@invalid.test", password=PW)


def _published(poster, ptype):
    return Listing.objects.create(
        poster=poster,
        title="Synthetic evidence unit",
        description="Call the poster on +254700000001",
        property_type=ptype,
        rent_ksh=10000,
        location_text="Synthetic area",
        caretaker_name="Care Taker",
        caretaker_phone="+254700000003",
        visibility=ListingVisibility.GENERAL,
        verification_badge=VerificationBadge.VERIFIED_POSTER,
        status=ListingStatus.PUBLISHED,
        lat="-1.280000",
        lng="36.820000",
    )


def _erase(user):
    c = APIClient()
    c.force_authenticate(user)
    return c.post(reverse("auth-erasure"), {"password": PW, "confirm": True}, format="json")


def _report(listing, reporter):
    return Report.objects.create(
        listing=listing,
        reporter=reporter,
        reason=ReportReason.FAKE_LISTING,
        details="Reporter-authored detail",
    )


@pytest.mark.django_db
def test_D_erasure_after_warning_returns_204_and_keeps_evidence(poster, ptype, staff, seeker):
    listing = _published(poster, ptype)
    report = _report(listing, seeker)
    resolve_report(report, reviewer=staff, status=ReportStatus.WARNED, reason="Warned after moderator review.")
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    assert Report.objects.filter(pk=report.pk).exists()
    assert ReportEnforcementEvent.objects.filter(report_id=report.pk).count() == 1


@pytest.mark.django_db
def test_D2_erasure_keeps_open_report_and_moderation_events(poster, ptype, staff, seeker):
    listing = Listing.objects.create(
        poster=poster, title="Synthetic evidence unit", property_type=ptype, rent_ksh=1,
        location_text="x", status=ListingStatus.PENDING_REVIEW,
    )
    approve_listing(listing, reviewer=staff, checklist={k: True for k in (
        "photos_match_description", "rent_plausible", "location_matches_area", "visibility_correct")})
    report = _report(listing, seeker)
    assert ListingModerationEvent.objects.filter(listing=listing).exists()
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    digest = subject_digest(poster.pk)
    assert Report.objects.filter(pk=report.pk, status=ReportStatus.OPEN).exists()
    assert ListingModerationEvent.objects.filter(listing_id=listing.pk).exists()
    shell = Listing.objects.get(pk=listing.pk)
    assert shell.poster_tombstone_digest == digest
    assert shell.status == ListingStatus.ARCHIVED


@pytest.mark.django_db
def test_poster_without_history_and_shell_is_scrubbed(poster, ptype):
    listing = _published(poster, ptype)
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    shell = Listing.objects.get(pk=listing.pk)
    assert shell.title == "" and shell.description == ""
    assert shell.caretaker_name == "" and shell.caretaker_phone == ""
    assert shell.lat is None and shell.lng is None and shell.location_text == ""
    assert shell.status == ListingStatus.ARCHIVED
    browse = APIClient().get(reverse("public-listings-list"))
    assert str(listing.pk) not in browse.content.decode()


@pytest.mark.django_db
def test_poster_with_takedown_report(poster, ptype, staff, seeker):
    listing = _published(poster, ptype)
    report = _report(listing, seeker)
    resolve_report(report, reviewer=staff, status=ReportStatus.TAKEN_DOWN, reason="Taken down after review.")
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    assert Report.objects.get(pk=report.pk).status == ReportStatus.TAKEN_DOWN
    assert ReportEnforcementEvent.objects.filter(report_id=report.pk).exists()
    assert ListingModerationEvent.objects.filter(listing_id=listing.pk).exists()


@pytest.mark.django_db
def test_reporter_erasure_keeps_report_detached(poster, ptype, staff, seeker):
    listing = _published(poster, ptype)
    report = _report(listing, seeker)
    resolve_report(report, reviewer=staff, status=ReportStatus.WARNED, reason="Warned after moderator review.")
    assert _erase(seeker).status_code == status.HTTP_204_NO_CONTENT
    kept = Report.objects.get(pk=report.pk)
    assert kept.reporter_id is None
    assert kept.reporter_tombstone_digest == subject_digest(seeker.pk)
    assert ReportEnforcementEvent.objects.filter(report_id=report.pk).exists()
    # Admin API never shows the old email and labels the erased reporter.
    admin = APIClient()
    admin.force_authenticate(staff)
    body = admin.get(reverse("admin-reports-list")).content.decode()
    assert "ev.seeker@invalid.test" not in body


def _brief_with_viewing(client_user, scout, listing, staff):
    brief = ScoutBrief.objects.create(
        client=client_user, budget_min_ksh=1, budget_max_ksh=2,
        preferred_areas="Client private area text", must_haves={"note": "client text"},
        assigned_scout=scout, current_stage=ScoutStage.VIEWINGS,
    )
    viewing = ViewingRecord.objects.create(
        brief=brief, listing=listing, status=ViewingStatus.SCHEDULED,
        scheduled_for=timezone.now() + timedelta(days=1),
    )
    ScoutAuditEvent.objects.create(brief=brief, actor=staff, action="viewing_scheduled",
                                   new_value={"viewing": str(viewing.id)})
    return brief, viewing


@pytest.mark.django_db
def test_poster_whose_listing_has_a_viewing(poster, ptype, staff, seeker):
    scout = User.objects.create_user(email="ev.scout@invalid.test", password=PW, role=Role.SCOUT)
    listing = _published(poster, ptype)
    brief, viewing = _brief_with_viewing(seeker, scout, listing, staff)
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    assert ViewingRecord.objects.filter(pk=viewing.pk).exists()
    assert ScoutAuditEvent.objects.filter(brief=brief).exists()


@pytest.mark.django_db
def test_client_erasure_keeps_viewings_and_audit_and_redacts_brief(poster, ptype, staff, seeker):
    scout = User.objects.create_user(email="ev.scout@invalid.test", password=PW, role=Role.SCOUT)
    listing = _published(poster, ptype)
    brief, viewing = _brief_with_viewing(seeker, scout, listing, staff)
    assert _erase(seeker).status_code == status.HTTP_204_NO_CONTENT
    kept = ScoutBrief.objects.get(pk=brief.pk)
    assert kept.client_tombstone_digest == subject_digest(seeker.pk)
    assert kept.preferred_areas == "" and kept.must_haves == {}
    assert ViewingRecord.objects.filter(pk=viewing.pk).exists()
    assert ScoutAuditEvent.objects.filter(brief=brief).count() == 1


@pytest.mark.django_db
def test_legal_hold_returns_409_not_500(poster, ptype, staff):
    _published(poster, ptype)
    LegalHold.objects.create(
        user=poster, reason="synthetic hold", expires_at=timezone.now() + timedelta(days=5),
        created_by=staff,
    )
    assert _erase(poster).status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_erased_jwts_fail(poster, ptype):
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": poster.email, "password": PW}, format="json")
    token = r.data["access"]
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert c.post(reverse("auth-erasure"), {"password": PW, "confirm": True}, format="json").status_code == 204
    assert c.get(reverse("auth-me")).status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_admin_report_queue_marks_subject_erased(poster, ptype, staff, seeker):
    listing = _published(poster, ptype)
    _report(listing, seeker)
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    admin = APIClient()
    admin.force_authenticate(staff)
    body = admin.get(reverse("admin-reports-list")).json()
    row = body["results"][0]
    assert row["subject_erased"] is True
    assert "ev.poster@invalid.test" not in str(body)
    # An erased subject cannot be republished through a restore.
    report = Report.objects.get()
    with pytest.raises(ValueError):
        resolve_report(report, reviewer=staff, status=ReportStatus.RESTORED, reason="Restore attempt here.")


@pytest.mark.django_db
def test_retention_job_purges_only_after_two_years(poster, ptype, staff, seeker):
    listing = _published(poster, ptype)
    report = _report(listing, seeker)
    resolve_report(report, reviewer=staff, status=ReportStatus.WARNED, reason="Warned after moderator review.")
    assert _erase(poster).status_code == status.HTTP_204_NO_CONTENT
    from apps.lifecycle.services import expire_retained_evidence

    assert expire_retained_evidence() == 0
    assert Report.objects.filter(pk=report.pk).exists()
    ErasureTombstone.objects.update(completed_at=timezone.now() - timedelta(days=366 * 2))
    call_command("run_data_lifecycle")
    assert not Report.objects.filter(pk=report.pk).exists()
    assert not ReportEnforcementEvent.objects.filter(report_id=report.pk).exists()
    assert not Listing.objects.filter(pk=listing.pk).exists()


@pytest.mark.django_db
def test_protected_conflict_maps_to_409_with_staff_queue_item(poster, monkeypatch):
    from django.db.models import ProtectedError

    from apps.lifecycle.models import AccountErasureRequest

    def boom(user):
        raise ProtectedError("synthetic", set())

    monkeypatch.setattr("apps.lifecycle.services.erase_account", boom)
    r = _erase(poster)
    assert r.status_code == status.HTTP_409_CONFLICT
    assert r.json() == {"detail": "This request cannot be completed."}
    assert AccountErasureRequest.objects.filter(user=poster, outcome="blocked").count() == 1


def test_evidence_foreign_keys_never_cascade():
    from django.db.models import CASCADE

    for model, field in (
        (Listing, "poster"),
        (Report, "listing"),
        (ListingModerationEvent, "listing"),
        (ScoutBrief, "client"),
        (ViewingRecord, "brief"),
        (ScoutAuditEvent, "brief"),
    ):
        assert model._meta.get_field(field).remote_field.on_delete is not CASCADE
    assert Report._meta.get_field("reporter").null is True
