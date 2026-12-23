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


# ---------------------------------------------------------------------------
# PR-9.72 / NF-SEC-076 / ADR-017 section 2: scout-authored text is redacted.
# ---------------------------------------------------------------------------

SCOUT_EMAIL = "r6.erasable.scout@audit.invalid"
SCOUT_NOTE = "Call me on 0712345678, I'm on site"


def _login_client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def _assigned_brief(seeker, scout, staff):
    from apps.scouts.models import ScoutBrief, ScoutStage

    brief = ScoutBrief.objects.create(
        client=seeker, budget_min_ksh=1, budget_max_ksh=2,
        preferred_areas="x", current_stage=ScoutStage.BRIEF,
    )
    r = _login_client(staff).post(
        reverse("admin-brief-assign-scout", args=[brief.id]),
        {"scout_id": str(scout.id)}, format="json",
    )
    assert r.status_code == 200, r.content
    return brief


def _scout_with_note(seeker, staff):
    scout = User.objects.create_user(email=SCOUT_EMAIL, password=PW, role=Role.SCOUT)
    brief = _assigned_brief(seeker, scout, staff)
    r = _login_client(scout).patch(
        reverse("scout-brief-stage", args=[brief.id]),
        {"stage": "scouting", "notes": SCOUT_NOTE}, format="json",
    )
    assert r.status_code == 200, r.content
    return scout, brief


@pytest.mark.django_db
def test_nfsec076_erased_scout_text_is_redacted_and_evidence_kept(seeker, staff):
    from apps.scouts.models import ScoutStageLog

    scout, brief = _scout_with_note(seeker, staff)
    before_logs = list(
        ScoutStageLog.objects.filter(brief=brief).values_list("stage", "created_at")
    )
    before_audit = list(
        ScoutAuditEvent.objects.filter(brief=brief).values_list("action", "new_value")
    )
    assert _erase(scout).status_code == status.HTTP_204_NO_CONTENT
    scout.refresh_from_db()
    assert scout.email.startswith("erased-") and not scout.is_active
    detail = _login_client(seeker).get(reverse("seeker-brief-detail", args=[brief.id]))
    blob = detail.content.decode()
    staff_view = _login_client(staff).get(reverse("admin-brief-list")).content.decode()
    for text in (blob, staff_view):
        assert SCOUT_EMAIL not in text.lower()
        assert "0712345678" not in text
    assert detail.data["assigned_scout_email"].startswith("erased-")
    assert (
        list(ScoutStageLog.objects.filter(brief=brief).values_list("stage", "created_at"))
        == before_logs
    )
    assert (
        list(ScoutAuditEvent.objects.filter(brief=brief).values_list("action", "new_value"))
        == before_audit
    )
    assert not ScoutAuditEvent.objects.filter(brief=brief, reason__contains="0712345678")


@pytest.mark.django_db
def test_nfsec076_new_assignment_writes_literal_without_email(seeker, staff):
    from apps.scouts.models import ScoutStageLog

    scout = User.objects.create_user(email=SCOUT_EMAIL, password=PW, role=Role.SCOUT)
    brief = _assigned_brief(seeker, scout, staff)
    notes = list(ScoutStageLog.objects.filter(brief=brief).values_list("notes", flat=True))
    assert "Scout assigned." in notes
    assert not any(SCOUT_EMAIL in n for n in notes)


@pytest.mark.django_db
def test_nfsec076_legacy_assignment_row_is_rewritten(seeker, staff):
    from apps.scouts.models import ScoutStage, ScoutStageLog

    scout = User.objects.create_user(email=SCOUT_EMAIL, password=PW, role=Role.SCOUT)
    brief = _assigned_brief(seeker, scout, staff)
    ScoutStageLog.objects.filter(brief=brief, notes="Scout assigned.").update(
        notes=f"Scout assigned: {SCOUT_EMAIL.upper()}"
    )
    ScoutStageLog.objects.create(
        brief=brief, stage=ScoutStage.SCOUTING, updated_by=staff,
        notes=f"Staff note mentioning {SCOUT_EMAIL}",
    )
    assert _erase(scout).status_code == status.HTTP_204_NO_CONTENT
    notes = list(ScoutStageLog.objects.filter(brief=brief).values_list("notes", flat=True))
    assert not any(SCOUT_EMAIL in n.lower() for n in notes)
    assert "Scout assigned." in notes
    assert "[Removed: account erased]" in notes


@pytest.mark.django_db
def test_nfsec076_redaction_label_is_not_a_substantive_scouting_note(seeker, staff):
    from apps.scouts.services import _has_substantive_scouting_note

    scout, brief = _scout_with_note(seeker, staff)
    assert _erase(scout).status_code == status.HTTP_204_NO_CONTENT
    brief.refresh_from_db()
    assert not _has_substantive_scouting_note(brief)
    new_scout = User.objects.create_user(
        email="r6.new.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    r = _login_client(staff).post(
        reverse("admin-brief-assign-scout", args=[brief.id]),
        {"scout_id": str(new_scout.id)}, format="json",
    )
    assert r.status_code == 200, r.content
    adv = _login_client(new_scout).patch(
        reverse("scout-brief-stage", args=[brief.id]), {"stage": "viewings"}, format="json"
    )
    assert adv.status_code == 400, adv.content


@pytest.mark.django_db
def test_nfsec076_viewing_evidence_note_redacted_status_kept(poster, ptype, staff, seeker):
    scout, brief = _scout_with_note(seeker, staff)
    listing = _published(poster, ptype)
    viewing = ViewingRecord.objects.create(
        brief=brief, listing=listing, status=ViewingStatus.ATTENDED,
        scheduled_for=timezone.now() - timedelta(days=1),
        attended_at=timezone.now(), attended_by=scout,
        evidence_note="Met agent, phone 0712345678",
    )
    assert _erase(scout).status_code == status.HTTP_204_NO_CONTENT
    viewing.refresh_from_db()
    assert "0712345678" not in viewing.evidence_note
    assert viewing.status == ViewingStatus.ATTENDED
    assert viewing.attended_at is not None


@pytest.mark.django_db
def test_nfsec076_restore_reapplies_redaction(seeker, staff, tmp_path):
    import json

    from apps.lifecycle.models import ErasureTombstone as Tomb
    from apps.lifecycle.services import export_tombstone_ledger
    from apps.scouts.models import ScoutStageLog

    scout, brief = _scout_with_note(seeker, staff)
    assert _erase(scout).status_code == status.HTTP_204_NO_CONTENT
    ledger = export_tombstone_ledger()
    # Simulate restoring a pre-erasure snapshot: original account and text return.
    Tomb.objects.all().delete()
    User.objects.filter(pk=scout.pk).update(
        email=SCOUT_EMAIL, is_active=True, role=Role.SCOUT
    )
    ScoutStageLog.objects.filter(brief=brief, updated_by=scout).update(notes=SCOUT_NOTE)
    ScoutStageLog.objects.filter(brief=brief, updated_by=staff).update(
        notes=f"Scout assigned: {SCOUT_EMAIL}"
    )
    ScoutAuditEvent.objects.filter(brief=brief, actor=scout).update(reason=SCOUT_NOTE)
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(ledger))
    call_command(
        "reconcile_restored_lifecycle", ledger=str(path), restore_run_id="r1",
        confirm_restore_reconciliation=True,
    )
    texts = list(ScoutStageLog.objects.filter(brief=brief).values_list("notes", flat=True))
    texts += list(ScoutAuditEvent.objects.filter(brief=brief).values_list("reason", flat=True))
    assert not any(SCOUT_EMAIL in t.lower() or "0712345678" in t for t in texts)


# ---------------------------------------------------------------------------
# PR-9.73 / NF-SEC-077: erasure redacts only the erased user's own briefs
# ---------------------------------------------------------------------------

VICTIM = "john.r7victim@audit.invalid"
ATTACKER = "r7victim@audit.invalid"


def _register_and_erase(email):
    from rest_framework.test import APIClient as _C

    anon = _C()
    r = anon.post(
        reverse("auth-register"), {"email": email, "password": PW, "role": "seeker"},
        format="json",
    )
    assert r.status_code in (200, 201, 202), r.content
    user = User.objects.get(email__iexact=email)
    assert _erase(user).status_code == status.HTTP_204_NO_CONTENT
    return user


def _third_party_texts(seeker, staff, text_email=VICTIM):
    from apps.scouts.models import ScoutStage, ScoutStageLog

    scout = User.objects.create_user(
        email="r7.sub.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    brief = _assigned_brief(seeker, scout, staff)
    reason = f"Fee agreed with parent {text_email} by phone on 2026-12-20"
    r = _login_client(staff).post(
        reverse("admin-finance-quote-service-fee", kwargs={"brief_id": brief.id}),
        {"amount": 3000, "reason": reason}, format="json",
    )
    assert r.status_code == 200, r.content
    note = f"Staff note: guardian is {text_email}"
    ScoutStageLog.objects.create(
        brief=brief, stage=ScoutStage.SCOUTING, updated_by=staff, notes=note
    )
    return brief, reason, note


@pytest.mark.django_db
def test_nfsec077_unrelated_suffix_account_erasure_keeps_third_party_text(seeker, staff):
    from apps.scouts.models import ScoutStageLog

    brief, reason, note = _third_party_texts(seeker, staff)
    _register_and_erase(ATTACKER)
    assert ScoutAuditEvent.objects.filter(brief=brief, reason=reason).exists()
    assert ScoutStageLog.objects.filter(brief=brief, notes=note).exists()


@pytest.mark.django_db
def test_nfsec077_unrelated_exact_address_erasure_keeps_text(seeker, staff):
    from apps.scouts.models import ScoutStageLog

    brief, reason, note = _third_party_texts(seeker, staff, text_email=ATTACKER)
    _register_and_erase(ATTACKER)
    assert ScoutAuditEvent.objects.filter(brief=brief, reason=reason).exists()
    assert ScoutStageLog.objects.filter(brief=brief, notes=note).exists()


@pytest.mark.django_db
def test_nfsec077_client_brief_named_email_is_still_redacted(staff):
    from apps.scouts.models import ScoutStage, ScoutStageLog

    client = User.objects.create_user(email=ATTACKER, password=PW, role=Role.SEEKER)
    scout = User.objects.create_user(
        email="r7.sub.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    brief = _assigned_brief(client, scout, staff)
    ScoutStageLog.objects.filter(brief=brief, notes="Scout assigned.").update(
        notes=f"Scout assigned: {ATTACKER.upper()}"
    )
    ScoutStageLog.objects.create(
        brief=brief, stage=ScoutStage.SCOUTING, updated_by=staff,
        notes=f"Client {ATTACKER}, call back",
    )
    ScoutAuditEvent.objects.create(
        brief=brief, actor=staff, action="note", reason=f"Spoke to {ATTACKER}."
    )
    assert _erase(client).status_code == status.HTTP_204_NO_CONTENT
    notes = list(ScoutStageLog.objects.filter(brief=brief).values_list("notes", flat=True))
    reasons = list(ScoutAuditEvent.objects.filter(brief=brief).values_list("reason", flat=True))
    assert not any(ATTACKER in t.lower() for t in notes + reasons)
    assert "Scout assigned." in notes
    assert "[Removed: account erased]" in notes
    assert "[Removed: account erased]" in reasons


@pytest.mark.django_db
def test_nfsec077_current_and_former_scout_briefs_are_participant_briefs(seeker, staff):
    from apps.scouts.models import ScoutStage, ScoutStageLog

    old = User.objects.create_user(email=SCOUT_EMAIL, password=PW, role=Role.SCOUT)
    new = User.objects.create_user(
        email="r7.new.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    brief = _assigned_brief(seeker, old, staff)
    r = _login_client(staff).post(
        reverse("admin-brief-assign-scout", args=[brief.id]),
        {"scout_id": str(new.id)}, format="json",
    )
    assert r.status_code == 200, r.content
    assert ScoutAuditEvent.objects.filter(brief=brief, action="reassign_scout").exists()
    ScoutStageLog.objects.create(
        brief=brief, stage=ScoutStage.SCOUTING, updated_by=staff,
        notes=f"Former scout {SCOUT_EMAIL} handed over",
    )
    other = _assigned_brief(seeker, new, staff)
    ScoutStageLog.objects.create(
        brief=other, stage=ScoutStage.SCOUTING, updated_by=staff,
        notes=f"Current scout {new.email} on site",
    )
    new_email = new.email
    assert _erase(old).status_code == status.HTTP_204_NO_CONTENT
    assert not ScoutStageLog.objects.filter(brief=brief, notes__icontains=SCOUT_EMAIL)
    assert _erase(new).status_code == status.HTTP_204_NO_CONTENT
    assert not ScoutStageLog.objects.filter(brief=other, notes__icontains=new_email)


@pytest.mark.django_db
def test_nfsec077_whole_token_match_on_participant_brief(staff):
    from apps.scouts.models import ScoutStage, ScoutStageLog

    client = User.objects.create_user(email=ATTACKER, password=PW, role=Role.SEEKER)
    scout = User.objects.create_user(
        email="r7.sub.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    brief = _assigned_brief(client, scout, staff)
    keep = f"Guardian is {VICTIM}"
    hit = f"Client is {ATTACKER.title()},"
    for n in (keep, hit):
        ScoutStageLog.objects.create(
            brief=brief, stage=ScoutStage.SCOUTING, updated_by=staff, notes=n
        )
    assert _erase(client).status_code == status.HTTP_204_NO_CONTENT
    notes = list(ScoutStageLog.objects.filter(brief=brief).values_list("notes", flat=True))
    assert keep in notes
    assert hit not in notes
    assert "[Removed: account erased]" in notes


@pytest.mark.django_db
def test_nfsec077_restore_replays_scoped_rule(seeker, staff, tmp_path):
    import json

    from apps.lifecycle.models import ErasureTombstone as Tomb
    from apps.lifecycle.services import export_tombstone_ledger
    from apps.scouts.models import ScoutStage, ScoutStageLog

    unrelated, reason, note = _third_party_texts(seeker, staff, text_email=ATTACKER)
    client = User.objects.create_user(email=ATTACKER, password=PW, role=Role.SEEKER)
    scout = User.objects.create_user(
        email="r7.own.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    own = _assigned_brief(client, scout, staff)
    ScoutStageLog.objects.create(
        brief=own, stage=ScoutStage.SCOUTING, updated_by=staff, notes=f"Client {ATTACKER}"
    )
    assert _erase(client).status_code == status.HTTP_204_NO_CONTENT
    ledger = export_tombstone_ledger()
    Tomb.objects.all().delete()
    User.objects.filter(pk=client.pk).update(email=ATTACKER, is_active=True)
    ScoutStageLog.objects.filter(brief=own, updated_by=staff).update(
        notes=f"Client {ATTACKER}"
    )
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(ledger))
    call_command(
        "reconcile_restored_lifecycle", ledger=str(path), restore_run_id="r2",
        confirm_restore_reconciliation=True,
    )
    own_notes = ScoutStageLog.objects.filter(brief=own).values_list("notes", flat=True)
    assert not any(ATTACKER in n.lower() for n in own_notes)
    assert ScoutAuditEvent.objects.filter(brief=unrelated, reason=reason).exists()
    assert ScoutStageLog.objects.filter(brief=unrelated, notes=note).exists()


# ---------------------------------------------------------------------------
# PR-9.74 / NF-SEC-078 (ADR-017 PR-9.74 amendment, option b): staff may
# self-erase; reasons on staff-only evidence actions are kept.
# ---------------------------------------------------------------------------

QUOTE_REASON = "Quoted 4500 after phone call with client on 2026-12-20 (ref MP-AUDIT-77)"
OVERRIDE_REASON = "Override: client unreachable, landlord MP-AUDIT-77 confirmed"


def _staff_evidence(seeker, staff):
    """A second admin authors a finance quote and a viewing override."""
    admin2 = User.objects.create_user(
        email="r7.staff2@audit.invalid", password=PW, role=Role.ADMIN, is_staff=True
    )
    scout = User.objects.create_user(
        email="r7.fin.scout@audit.invalid", password=PW, role=Role.SCOUT
    )
    brief = _assigned_brief(seeker, scout, staff)
    a2 = _login_client(admin2)
    r = a2.post(
        reverse("admin-finance-quote-service-fee", args=[brief.id]),
        {"amount": 4500, "reason": QUOTE_REASON}, format="json",
    )
    assert r.status_code == 200, r.content
    viewing = ViewingRecord.objects.create(
        brief=brief, status="attended", attended_at=timezone.now(),
        evidence_note="seen on site by scout", attended_by=scout,
    )
    ov = a2.post(
        reverse("admin-viewing-override-complete", args=[brief.id, viewing.id]),
        {"reason": OVERRIDE_REASON}, format="json",
    )
    assert ov.status_code == 200, ov.content
    return admin2, brief, viewing


def _assert_staff_reasons_kept(brief, viewing):
    fin = ScoutAuditEvent.objects.get(brief=brief, action="service_fee_quote")
    viewing.refresh_from_db()
    assert fin.reason == QUOTE_REASON
    assert fin.new_value is not None
    assert "MP-AUDIT-77" in viewing.staff_override_reason
    done = ScoutAuditEvent.objects.get(brief=brief, action="viewing_staff_override_completed")
    assert "MP-AUDIT-77" in done.reason


@pytest.mark.django_db
def test_nfsec078_staff_self_erasure_keeps_staff_evidence_reasons(seeker, staff):
    admin2, brief, viewing = _staff_evidence(seeker, staff)
    assert _erase(admin2).status_code == status.HTTP_204_NO_CONTENT
    admin2.refresh_from_db()
    assert admin2.email.startswith("erased-") and not admin2.is_active
    _assert_staff_reasons_kept(brief, viewing)


@pytest.mark.django_db
def test_nfsec078_demoted_former_admin_keeps_staff_evidence_reasons(seeker, staff):
    admin2, brief, viewing = _staff_evidence(seeker, staff)
    User.objects.filter(pk=admin2.pk).update(role=Role.SEEKER, is_staff=False)
    admin2.refresh_from_db()
    assert _erase(admin2).status_code == status.HTTP_204_NO_CONTENT
    _assert_staff_reasons_kept(brief, viewing)


@pytest.mark.django_db
def test_nfsec078_scout_reasons_still_redacted(seeker, staff):
    scout, brief = _scout_with_note(seeker, staff)
    ScoutAuditEvent.objects.create(
        brief=brief, actor=scout, action="viewing_attended", reason=SCOUT_NOTE
    )
    assert _erase(scout).status_code == status.HTTP_204_NO_CONTENT
    reasons = ScoutAuditEvent.objects.filter(brief=brief, actor=scout).values_list(
        "reason", flat=True
    )
    assert list(reasons) == ["[Removed: account erased]"]


@pytest.mark.django_db
def test_nfsec078_restore_replays_staff_rule(seeker, staff, tmp_path):
    import json

    from apps.lifecycle.models import ErasureTombstone as Tomb
    from apps.lifecycle.services import export_tombstone_ledger

    admin2, brief, viewing = _staff_evidence(seeker, staff)
    assert _erase(admin2).status_code == status.HTTP_204_NO_CONTENT
    email = "r7.staff2@audit.invalid"
    ledger = export_tombstone_ledger()
    Tomb.objects.all().delete()
    User.objects.filter(pk=admin2.pk).update(email=email, is_active=True)
    path = tmp_path / "ledger.json"
    path.write_text(json.dumps(ledger))
    call_command(
        "reconcile_restored_lifecycle", ledger=str(path), restore_run_id="r3",
        confirm_restore_reconciliation=True,
    )
    _assert_staff_reasons_kept(brief, viewing)
