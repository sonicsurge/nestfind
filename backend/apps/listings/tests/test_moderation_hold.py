"""PR-9.37: a moderation hold blocks poster republication (FE-01)."""

from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.media import normalize_public_image
from apps.listings.models import (
    Listing,
    ListingModerationAction,
    ListingModerationEvent,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    Report,
    ReportReason,
    ReportStatus,
    VerificationBadge,
)
from apps.listings.services import (
    publish_listing_media,
    resolve_report,
    restore_listing_publication,
)


def _auth_as(client, user):
    login = client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="hold.poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
        phone="+254711111201",
    )


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="hold.seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
        phone="+254700000201",
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="hold.admin@example.com", password="StrongPass123!"
    )


@pytest.fixture
def listing(db, poster):
    kind = PropertyType.objects.create(name="Hold kind", slug="hold-kind", is_system=True)
    item = Listing.objects.create(
        poster=poster,
        title="Held bedsitter",
        description="Near campus",
        property_type=kind,
        rent_ksh=12000,
        location_text="Nairobi",
        visibility=ListingVisibility.GENERAL,
        verification_badge=VerificationBadge.VERIFIED_POSTER,
        status=ListingStatus.PUBLISHED,
    )
    buf = BytesIO()
    Image.new("RGB", (8, 8), color=(10, 20, 30)).save(buf, format="PNG")
    photo = ListingPhoto(listing=item, sort_order=0)
    upload = SimpleUploadedFile("h.png", buf.getvalue(), content_type="image/png")
    photo.quarantine_image.save("h.upload", upload, save=False)
    upload.seek(0)
    photo.normalized_image.save("h.jpg", normalize_public_image(upload), save=False)
    photo.save()
    publish_listing_media(item)
    return item


def _report(listing, seeker):
    return Report.objects.create(
        listing=listing, reporter=seeker, reason=ReportReason.FAKE_LISTING
    )


def _takedown(report, staff):
    return resolve_report(
        report,
        reviewer=staff,
        status=ReportStatus.TAKEN_DOWN,
        reason="Confirmed fake listing after review.",
    )


def _public_status(listing):
    return APIClient().get(
        reverse("public-listings-detail", args=[listing.id])
    ).status_code


@pytest.mark.django_db
def test_poster_cannot_self_restore_moderator_takedown(listing, poster, seeker, staff):
    report = _report(listing, seeker)
    _takedown(report, staff)
    assert _public_status(listing) == 404

    client = APIClient()
    _auth_as(client, poster)
    url = reverse("poster-listings-detail", args=[listing.id])
    res = client.patch(url, {"status": "published"}, format="json")
    assert res.status_code == status.HTTP_409_CONFLICT

    listing.refresh_from_db()
    report.refresh_from_db()
    assert listing.status == ListingStatus.ARCHIVED
    assert listing.moderation_hold_at is not None
    assert report.status == ReportStatus.TAKEN_DOWN
    assert _public_status(listing) == 404
    photo = listing.photos.get()
    assert not photo.published_image
    detail = client.get(url)
    assert detail.data["moderation_hold"] is True
    assert "moderation_hold_source" not in detail.data


@pytest.mark.django_db
def test_withdraw_takedown_cancel_edit_does_not_republish(listing, poster, seeker, staff):
    client = APIClient()
    _auth_as(client, poster)
    url = reverse("poster-listings-detail", args=[listing.id])
    assert client.patch(url, {"status": "draft"}, format="json").status_code == 200

    report = _report(listing, seeker)
    _takedown(report, staff)
    listing.refresh_from_db()
    assert listing.status == ListingStatus.DRAFT
    assert listing.moderation_hold_at is not None

    res = client.post(reverse("poster-listings-cancel-edit", args=[listing.id]))
    assert res.status_code == status.HTTP_409_CONFLICT
    listing.refresh_from_db()
    assert listing.status == ListingStatus.DRAFT
    assert _public_status(listing) == 404


@pytest.mark.django_db
def test_cancel_edit_blocked_on_held_archived_draft(listing, poster, seeker, staff):
    _takedown(_report(listing, seeker), staff)
    client = APIClient()
    _auth_as(client, poster)
    url = reverse("poster-listings-detail", args=[listing.id])
    assert client.patch(url, {"status": "draft"}, format="json").status_code == 200
    res = client.post(reverse("poster-listings-cancel-edit", args=[listing.id]))
    assert res.status_code == status.HTTP_409_CONFLICT
    listing.refresh_from_db()
    assert listing.status == ListingStatus.DRAFT


@pytest.mark.django_db
def test_verification_revocation_quarantine_sets_hold(listing, poster, staff):
    from apps.verification.models import VerificationApplication, VerificationStatus
    from apps.verification.services import revoke_application

    application = VerificationApplication.objects.create(
        user=poster, status=VerificationStatus.APPROVED
    )
    revoke_application(application, reviewer=staff, reason="Fraud confirmed.")
    listing.refresh_from_db()
    assert listing.status == ListingStatus.ARCHIVED
    assert listing.moderation_hold_at is not None

    poster.refresh_from_db()
    poster.is_verified_poster = True  # re-verified later
    poster.save(update_fields=["is_verified_poster"])
    client = APIClient()
    _auth_as(client, poster)
    res = client.patch(
        reverse("poster-listings-detail", args=[listing.id]),
        {"status": "published"},
        format="json",
    )
    assert res.status_code == status.HTTP_409_CONFLICT


@pytest.mark.django_db
def test_staff_report_restore_clears_hold_and_records_events(
    listing, seeker, staff
):
    report = _report(listing, seeker)
    _takedown(report, staff)
    resolve_report(
        report,
        reviewer=staff,
        status=ReportStatus.RESTORED,
        reason="Clarified; listing may return to browse.",
    )
    listing.refresh_from_db()
    assert listing.status == ListingStatus.PUBLISHED
    assert listing.moderation_hold_at is None
    actions = set(
        ListingModerationEvent.objects.filter(listing=listing).values_list(
            "action", flat=True
        )
    )
    assert ListingModerationAction.HOLD_SET in actions
    assert ListingModerationAction.HOLD_CLEARED in actions
    assert _public_status(listing) == 200


@pytest.mark.django_db
def test_restore_primitive_refuses_while_held(listing, seeker, staff):
    _takedown(_report(listing, seeker), staff)
    listing.refresh_from_db()
    with pytest.raises(ValueError, match="moderation"):
        restore_listing_publication(listing)
    listing.refresh_from_db()
    assert listing.status == ListingStatus.ARCHIVED


@pytest.mark.django_db
def test_staff_reapproval_clears_hold(listing, poster, seeker, staff):
    from apps.listings.services import approve_listing

    _takedown(_report(listing, seeker), staff)
    client = APIClient()
    _auth_as(client, poster)
    url = reverse("poster-listings-detail", args=[listing.id])
    client.patch(url, {"status": "draft"}, format="json")
    assert client.post(
        reverse("poster-listings-submit", args=[listing.id])
    ).status_code == 200
    approve_listing(
        listing,
        reviewer=staff,
        checklist={
            "photos_match_description": True,
            "rent_plausible": True,
            "location_matches_area": True,
            "visibility_correct": True,
        },
        override_reason="Reviewed after take-down; poster corrected content.",
    )
    listing.refresh_from_db()
    assert listing.status == ListingStatus.PUBLISHED
    assert listing.moderation_hold_at is None


@pytest.mark.django_db(transaction=True)
def test_concurrent_poster_restore_and_takedown_end_held():
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections

    poster = User.objects.create_user(
        email="hold.concurrent.poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )
    reviewer = User.objects.create_superuser(
        email="hold.concurrent.admin@example.com", password="StrongPass123!"
    )
    reporter = User.objects.create_user(
        email="hold.concurrent.seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )
    kind = PropertyType.objects.create(name="Hold race", slug="hold-race", is_system=True)
    listing = Listing.objects.create(
        poster=poster,
        title="Race",
        property_type=kind,
        rent_ksh=10000,
        location_text="Synthetic",
        status=ListingStatus.PUBLISHED,
    )
    report = _report(listing, reporter)
    barrier = Barrier(2)

    def run(kind_):
        close_old_connections()
        try:
            local = Listing.objects.get(pk=listing.pk)
            barrier.wait(timeout=10)
            try:
                if kind_ == "takedown":
                    _takedown(Report.objects.get(pk=report.pk), reviewer)
                else:
                    restore_listing_publication(local)
            except ValueError:
                pass
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(run, ("takedown", "restore")))

    listing.refresh_from_db()
    assert listing.status == ListingStatus.ARCHIVED
    assert listing.moderation_hold_at is not None
