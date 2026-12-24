"""ADR-016: viewing attendance and audited finance action matrix."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import Listing, ListingStatus, ListingVisibility, PropertyType
from apps.scouts.models import ScoutStage, ViewingRecord, ViewingStatus
from apps.universities.models import University


@pytest.fixture
def api_client():
    return APIClient()


def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="vf-seeker@example.com", password="StrongPass123!", role=Role.SEEKER
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="vf-scout@example.com", password="StrongPass123!", role=Role.SCOUT
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="vf-admin@example.com", password="StrongPass123!"
    )


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="vf-poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )


def _png():
    buf = BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, format="PNG")
    return SimpleUploadedFile("p.png", buf.getvalue(), content_type="image/png")


@pytest.fixture
def published_listing(poster, db):
    prop = PropertyType.objects.create(name="Bedsitter", slug="bedsitter-vf")
    uni = University.objects.create(name="Test U", slug="test-u-vf")
    listing = Listing.objects.create(
        poster=poster,
        title="Viewing test listing",
        description="A published home for accompanied viewing tests.",
        property_type=prop,
        university=uni,
        rent_ksh=20000,
        deposit_ksh=20000,
        location_text="Kilimani",
        lat=Decimal("-1.292100"),
        lng=Decimal("36.821900"),
        visibility=ListingVisibility.GENERAL,
        status=ListingStatus.PUBLISHED,
    )
    return listing


def _create_brief_in_viewings(api_client, seeker, scout, staff):
    _auth_as(api_client, seeker)
    created = api_client.post(
        reverse("seeker-brief-list-create"),
        {
            "budget_min_ksh": 10000,
            "budget_max_ksh": 30000,
            "preferred_areas": "Kilimani",
            "must_haves": {},
        },
        format="json",
    )
    assert created.status_code == status.HTTP_201_CREATED
    brief_id = created.data["id"]
    _auth_as(api_client, staff)
    assert (
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    _auth_as(api_client, scout)
    assert (
        api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.SCOUTING, "notes": "Shortlisted three options."},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    assert (
        api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.VIEWINGS, "notes": "Ready for accompanied viewings."},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    return brief_id


def _complete_viewing(api_client, *, brief_id, listing, seeker, scout):
    _auth_as(api_client, scout)
    scheduled = api_client.post(
        reverse("scout-viewing-create", kwargs={"brief_id": brief_id}),
        {
            "listing_id": str(listing.id),
            "scheduled_for": (timezone.now() + timedelta(days=1)).isoformat(),
        },
        format="json",
    )
    assert scheduled.status_code == status.HTTP_201_CREATED
    viewing_id = scheduled.data["id"]
    attended = api_client.post(
        reverse(
            "scout-viewing-attend",
            kwargs={"brief_id": brief_id, "viewing_id": viewing_id},
        ),
        {"evidence_note": "Client attended with scout on site."},
        format="json",
    )
    assert attended.status_code == status.HTTP_200_OK
    assert attended.data["status"] == ViewingStatus.ATTENDED
    _auth_as(api_client, seeker)
    confirmed = api_client.post(
        reverse(
            "seeker-viewing-confirm",
            kwargs={"brief_id": brief_id, "viewing_id": viewing_id},
        ),
        format="json",
    )
    assert confirmed.status_code == status.HTTP_200_OK
    assert confirmed.data["status"] == ViewingStatus.COMPLETED
    return viewing_id


@pytest.mark.django_db
def test_schedule_requires_published_listing_and_viewings_stage(
    api_client, seeker, scout, staff, published_listing
):
    brief_id = _create_brief_in_viewings(api_client, seeker, scout, staff)
    _auth_as(api_client, scout)
    missing = api_client.post(
        reverse("scout-viewing-create", kwargs={"brief_id": brief_id}),
        {"completed": True, "evidence_note": "old shape"},
        format="json",
    )
    assert missing.status_code == status.HTTP_400_BAD_REQUEST

    draft = published_listing
    draft.status = ListingStatus.DRAFT
    draft.save(update_fields=["status", "updated_at"])
    bad = api_client.post(
        reverse("scout-viewing-create", kwargs={"brief_id": brief_id}),
        {
            "listing_id": str(draft.id),
            "scheduled_for": (timezone.now() + timedelta(hours=2)).isoformat(),
        },
        format="json",
    )
    assert bad.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_cannot_leave_viewings_without_completed_viewing(
    api_client, seeker, scout, staff, published_listing
):
    brief_id = _create_brief_in_viewings(api_client, seeker, scout, staff)
    _auth_as(api_client, scout)
    blocked = api_client.patch(
        reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
        {"stage": ScoutStage.NEGOTIATION, "notes": "Trying to leave early."},
        format="json",
    )
    assert blocked.status_code == status.HTTP_400_BAD_REQUEST
    assert "accompanied viewing" in blocked.data["detail"].lower()

    _complete_viewing(
        api_client,
        brief_id=brief_id,
        listing=published_listing,
        seeker=seeker,
        scout=scout,
    )
    _auth_as(api_client, scout)
    advanced = api_client.patch(
        reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
        {"stage": ScoutStage.NEGOTIATION, "notes": "Negotiation started."},
        format="json",
    )
    assert advanced.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_fee_requires_completed_viewing_not_stage(
    api_client, seeker, scout, staff, published_listing
):
    brief_id = _create_brief_in_viewings(api_client, seeker, scout, staff)
    _auth_as(api_client, scout)
    detail = api_client.get(reverse("scout-brief-list"))
    row = next(b for b in detail.data if b["id"] == brief_id)
    assert row["payment_allowed"] is False

    _auth_as(api_client, staff)
    early = api_client.post(
        reverse("admin-finance-mark-service-fee-paid", kwargs={"brief_id": brief_id}),
        {"reason": "Trying to mark fee before a completed viewing."},
        format="json",
    )
    assert early.status_code == status.HTTP_400_BAD_REQUEST

    _complete_viewing(
        api_client,
        brief_id=brief_id,
        listing=published_listing,
        seeker=seeker,
        scout=scout,
    )
    _auth_as(api_client, staff)
    quote = api_client.post(
        reverse("admin-finance-quote-service-fee", kwargs={"brief_id": brief_id}),
        {"amount": 3000, "reason": "Quoted after completed accompanied viewing."},
        format="json",
    )
    assert quote.status_code == status.HTTP_200_OK
    paid = api_client.post(
        reverse("admin-finance-mark-service-fee-paid", kwargs={"brief_id": brief_id}),
        {"reason": "Offline service fee receipt verified by admin."},
        format="json",
    )
    assert paid.status_code == status.HTTP_200_OK
    assert paid.data["service_fee_paid"] is True
    assert paid.data["payment_allowed"] is True


@pytest.mark.django_db
def test_commission_ordering_and_lease_reverse_rules(api_client, seeker, scout, staff):
    brief_id = _create_brief_in_viewings(api_client, seeker, scout, staff)
    _auth_as(api_client, staff)
    amount_early = api_client.post(
        reverse("admin-finance-set-commission-amount", kwargs={"brief_id": brief_id}),
        {"amount": 5000, "reason": "Cannot set commission before lease."},
        format="json",
    )
    assert amount_early.status_code == status.HTTP_400_BAD_REQUEST

    lease = api_client.post(
        reverse("admin-finance-confirm-lease", kwargs={"brief_id": brief_id}),
        {"reason": "Lease documents reviewed and confirmed offline."},
        format="json",
    )
    assert lease.status_code == status.HTTP_200_OK
    amount = api_client.post(
        reverse("admin-finance-set-commission-amount", kwargs={"brief_id": brief_id}),
        {"amount": 5000, "reason": "Landlord commission amount agreed at signing."},
        format="json",
    )
    assert amount.status_code == status.HTTP_200_OK
    paid_early = api_client.post(
        reverse("admin-finance-mark-commission-paid", kwargs={"brief_id": brief_id}),
        {"reason": "Commission receipt recorded offline by admin."},
        format="json",
    )
    assert paid_early.status_code == status.HTTP_200_OK

    reverse_lease = api_client.post(
        reverse("admin-finance-reverse-lease", kwargs={"brief_id": brief_id}),
        {"reason": "Should fail while commission remains paid."},
        format="json",
    )
    assert reverse_lease.status_code == status.HTTP_400_BAD_REQUEST

    assert (
        api_client.post(
            reverse(
                "admin-finance-reverse-commission-paid", kwargs={"brief_id": brief_id}
            ),
            {"reason": "Commission payment cleared before lease reverse."},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    assert (
        api_client.post(
            reverse(
                "admin-finance-clear-commission-amount", kwargs={"brief_id": brief_id}
            ),
            {"reason": "Commission amount cleared before lease reverse."},
            format="json",
        ).status_code
        == status.HTTP_200_OK
    )
    cleared = api_client.post(
        reverse("admin-finance-reverse-lease", kwargs={"brief_id": brief_id}),
        {"reason": "Lease reversed after commission clearance."},
        format="json",
    )
    assert cleared.status_code == status.HTTP_200_OK
    assert cleared.data["lease_confirmed"] is False


@pytest.mark.django_db
def test_staff_override_after_attendance_only(
    api_client, seeker, scout, staff, published_listing
):
    brief_id = _create_brief_in_viewings(api_client, seeker, scout, staff)
    _auth_as(api_client, scout)
    scheduled = api_client.post(
        reverse("scout-viewing-create", kwargs={"brief_id": brief_id}),
        {
            "listing_id": str(published_listing.id),
            "scheduled_for": (timezone.now() + timedelta(days=1)).isoformat(),
        },
        format="json",
    )
    viewing_id = scheduled.data["id"]
    _auth_as(api_client, staff)
    too_soon = api_client.post(
        reverse(
            "admin-viewing-override-complete",
            kwargs={"brief_id": brief_id, "viewing_id": viewing_id},
        ),
        {"reason": "Trying to override before attendance is recorded."},
        format="json",
    )
    assert too_soon.status_code == status.HTTP_400_BAD_REQUEST

    _auth_as(api_client, scout)
    api_client.post(
        reverse(
            "scout-viewing-attend",
            kwargs={"brief_id": brief_id, "viewing_id": viewing_id},
        ),
        {"evidence_note": "Scout attended; client unreachable after visit."},
        format="json",
    )
    _auth_as(api_client, staff)
    short = api_client.post(
        reverse(
            "admin-viewing-override-complete",
            kwargs={"brief_id": brief_id, "viewing_id": viewing_id},
        ),
        {"reason": "too short"},
        format="json",
    )
    assert short.status_code == status.HTTP_400_BAD_REQUEST
    ok = api_client.post(
        reverse(
            "admin-viewing-override-complete",
            kwargs={"brief_id": brief_id, "viewing_id": viewing_id},
        ),
        {
            "reason": "Client unreachable after accompanied visit; staff override recorded."
        },
        format="json",
    )
    assert ok.status_code == status.HTTP_200_OK
    assert ok.data["status"] == ViewingStatus.COMPLETED


@pytest.mark.django_db(transaction=True)
def test_reassignment_cancels_future_scheduled_viewings(
    api_client, seeker, scout, staff, published_listing
):
    brief_id = _create_brief_in_viewings(api_client, seeker, scout, staff)
    _auth_as(api_client, scout)
    scheduled = api_client.post(
        reverse("scout-viewing-create", kwargs={"brief_id": brief_id}),
        {
            "listing_id": str(published_listing.id),
            "scheduled_for": (timezone.now() + timedelta(days=2)).isoformat(),
        },
        format="json",
    )
    viewing_id = scheduled.data["id"]
    replacement = User.objects.create_user(
        email="vf-replacement@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
    )
    _auth_as(api_client, staff)
    reassigned = api_client.post(
        reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
        {"scout_id": str(replacement.id)},
        format="json",
    )
    assert reassigned.status_code == status.HTTP_200_OK
    viewing = ViewingRecord.objects.get(pk=viewing_id)
    assert viewing.status == ViewingStatus.CANCELLED
    _auth_as(api_client, scout)
    assert (
        api_client.get(reverse("scout-brief-list")).data == []
        or all(row["id"] != brief_id for row in api_client.get(reverse("scout-brief-list")).data)
    )
