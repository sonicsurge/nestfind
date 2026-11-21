import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import (
    GUARDIAN_UPDATE_COPY,
    GuardianUpdateCode,
    ScoutAuditEvent,
    ScoutBrief,
    ScoutStage,
)
from apps.scouts.services import get_active_brief_by_share_token


@pytest.mark.django_db
def test_guardian_capability_is_not_stored_raw():
    client = User.objects.create_user(
        email="client-wave3@example.com", password="StrongPass123!", role=Role.SEEKER
    )
    brief = ScoutBrief.objects.create(
        client=client, budget_min_ksh=1, budget_max_ksh=2, preferred_areas="Nairobi"
    )
    api = APIClient()
    api.force_authenticate(client)
    response = api.post(
        reverse("seeker-brief-share", kwargs={"brief_id": brief.id}), {}, format="json"
    )
    assert response.status_code == 200
    brief.refresh_from_db()
    assert response.data["token"] not in brief.share_token_hash
    assert brief.share_token_prefix == response.data["token"][:16]

    # Prefixes are an index, not credentials: an artificial collision must not
    # prevent the correct password-hash match from being found.
    ScoutBrief.objects.create(
        client=client,
        budget_min_ksh=1,
        budget_max_ksh=2,
        preferred_areas="Nairobi",
        share_token_prefix=brief.share_token_prefix,
        share_token_hash="not-a-valid-match",
    )
    assert get_active_brief_by_share_token(response.data["token"]).id == brief.id


@pytest.mark.django_db
def test_scout_publishes_only_guardian_update_codes():
    client = User.objects.create_user(
        email="note-client@example.com", password="StrongPass123!", role=Role.SEEKER
    )
    scout = User.objects.create_user(
        email="note-scout@example.com", password="StrongPass123!", role=Role.SCOUT
    )
    brief = ScoutBrief.objects.create(
        client=client,
        assigned_scout=scout,
        budget_min_ksh=1,
        budget_max_ksh=2,
        preferred_areas="Nairobi",
        current_stage=ScoutStage.SCOUTING,
        guardian_safe_note="legacy free text must clear",
    )
    api = APIClient()
    api.force_authenticate(scout)
    updated = api.patch(
        reverse("scout-brief-stage", kwargs={"brief_id": brief.id}),
        {
            "stage": ScoutStage.SCOUTING,
            "guardian_update": GuardianUpdateCode.HOMES_SHORTLISTED,
        },
        format="json",
    )
    assert updated.status_code == 200
    brief.refresh_from_db()
    assert brief.guardian_update_code == GuardianUpdateCode.HOMES_SHORTLISTED
    assert brief.guardian_safe_note == ""
    event = ScoutAuditEvent.objects.get(brief=brief, action="guardian_update")
    assert event.old_value == {"code": ""}
    assert event.new_value == {"code": GuardianUpdateCode.HOMES_SHORTLISTED}

    # Seeker owns share create; scout cannot mint the capability URL.
    api.force_authenticate(client)
    share = api.post(
        reverse("seeker-brief-share", kwargs={"brief_id": brief.id}),
        {},
        format="json",
    )
    assert share.status_code == 200
    public = APIClient().get(
        reverse("public-brief-share", kwargs={"token": share.data["token"]})
    )
    assert public.status_code == 200
    assert public.data["guardian_update"] == GuardianUpdateCode.HOMES_SHORTLISTED
    assert (
        public.data["guardian_update_text"]
        == GUARDIAN_UPDATE_COPY[GuardianUpdateCode.HOMES_SHORTLISTED]
    )
    assert "guardian_note" not in public.data
    assert "legacy" not in str(public.data).lower()

    api.force_authenticate(scout)
    rejected_free = api.patch(
        reverse("scout-brief-stage", kwargs={"brief_id": brief.id}),
        {
            "stage": ScoutStage.SCOUTING,
            "guardian_note": "Call +254 700 000 000.",
        },
        format="json",
    )
    assert rejected_free.status_code == 400

    rejected_unknown = api.patch(
        reverse("scout-brief-stage", kwargs={"brief_id": brief.id}),
        {
            "stage": ScoutStage.SCOUTING,
            "guardian_update": "pay_deposit_now",
        },
        format="json",
    )
    assert rejected_unknown.status_code == 400
