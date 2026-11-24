import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import (
    Listing,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    Report,
    ReportEnforcementEvent,
    ReportReason,
    ReportStatus,
    VerificationBadge,
)
from apps.universities.models import University

APPROVE_PAYLOAD = {
    "checklist": {
        "photos_match_description": True,
        "rent_plausible": True,
        "location_matches_area": True,
        "visibility_correct": True,
    }
}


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
        email="adminops.seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
        phone="+254700000101",
    )


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="adminops.poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
        phone="+254711111101",
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="adminops.admin@example.com",
        password="StrongPass123!",
    )


@pytest.fixture
def property_type(db):
    return PropertyType.objects.create(
        name="Bedsitter", slug="bedsitter-admin-ops", is_system=True
    )


@pytest.fixture
def university(db):
    return University.objects.create(
        name="Kenyatta University",
        slug="ku-admin-ops",
        campus_lat="-1.1800",
        campus_lng="36.9350",
    )


def _publish(poster, property_type, university=None, *, title="Reported bedsitter"):
    return Listing.objects.create(
        poster=poster,
        title=title,
        description="Near campus",
        property_type=property_type,
        rent_ksh=12000,
        bedrooms=0,
        is_furnished=True,
        utilities={"wifi": True},
        location_text="Nairobi",
        visibility=ListingVisibility.GENERAL,
        university=university,
        verification_badge=VerificationBadge.VERIFIED_POSTER,
        status=ListingStatus.PUBLISHED,
    )


def _pending(poster, property_type):
    return Listing.objects.create(
        poster=poster,
        title="Pending review unit",
        description="Awaiting admin",
        property_type=property_type,
        rent_ksh=9000,
        bedrooms=0,
        is_furnished=False,
        utilities={},
        location_text="Nairobi",
        visibility=ListingVisibility.GENERAL,
        verification_badge=VerificationBadge.VERIFIED_POSTER,
        status=ListingStatus.PENDING_REVIEW,
    )


@pytest.mark.django_db
class TestAdminReports:
    def test_prior_enforcement_is_minimised_reviewer_context(
        self, api_client, poster, property_type, seeker, staff
    ):
        listing = _publish(poster, property_type)
        previous = Report.objects.create(
            listing=listing, reporter=seeker, reason=ReportReason.FAKE_LISTING
        )
        ReportEnforcementEvent.objects.create(
            report=previous,
            actor=staff,
            action=ReportStatus.WARNED,
            reason="A prior warning with enough detail.",
        )
        current = Report.objects.create(
            listing=listing, reporter=seeker, reason=ReportReason.OTHER
        )
        _auth_as(api_client, staff)
        response = api_client.get(reverse("admin-reports-list"))
        payload = next(item for item in response.data["results"] if item["id"] == str(current.id))
        assert payload["prior_enforcement"]
        assert payload["prior_enforcement"][0]["action"] == ReportStatus.WARNED
        assert set(payload["prior_enforcement"][0]) == {"action", "created_at"}

    def test_staff_lists_and_resolves_report(
        self, api_client, poster, property_type, university, seeker, staff
    ):
        listing = _publish(poster, property_type, university)
        report = Report.objects.create(
            listing=listing,
            reporter=seeker,
            reason=ReportReason.FAKE_LISTING,
            details="Looks fake",
        )

        _auth_as(api_client, staff)
        listed = api_client.get(
            reverse("admin-reports-list"),
            {"status": ReportStatus.OPEN},
        )
        assert listed.status_code == status.HTTP_200_OK
        assert listed.data["count"] == 1
        assert len(listed.data["results"]) == 1
        assert listed.data["results"][0]["id"] == str(report.id)
        assert listed.data["results"][0]["listing_title"] == listing.title
        assert listed.data["results"][0]["reporter_email"] == seeker.email

        resolved = api_client.post(
            reverse("admin-reports-resolve", kwargs={"report_id": report.id}),
            {
                "status": ReportStatus.WARNED,
                "reason": "Poster received a formal policy warning.",
            },
            format="json",
        )
        assert resolved.status_code == status.HTTP_200_OK
        assert resolved.data["status"] == ReportStatus.WARNED
        assert resolved.data["resolved_by_id"] == str(staff.id)

        report.refresh_from_db()
        assert report.status == ReportStatus.WARNED
        assert report.resolved_by_id == staff.id

        again = api_client.post(
            reverse("admin-reports-resolve", kwargs={"report_id": report.id}),
            {
                "status": ReportStatus.DISMISSED,
                "reason": "Report lacks sufficient supporting evidence.",
            },
            format="json",
        )
        assert again.status_code == status.HTTP_400_BAD_REQUEST

    def test_staff_can_dismiss_report(
        self, api_client, poster, property_type, seeker, staff
    ):
        listing = _publish(poster, property_type)
        report = Report.objects.create(
            listing=listing,
            reporter=seeker,
            reason=ReportReason.OTHER,
            details="",
        )
        _auth_as(api_client, staff)
        dismissed = api_client.post(
            reverse("admin-reports-resolve", kwargs={"report_id": report.id}),
            {
                "status": ReportStatus.DISMISSED,
                "reason": "Report lacks sufficient supporting evidence.",
            },
            format="json",
        )
        assert dismissed.status_code == status.HTTP_200_OK
        assert dismissed.data["status"] == ReportStatus.DISMISSED

    def test_non_admin_forbidden_on_reports(
        self, api_client, poster, property_type, seeker, staff
    ):
        listing = _publish(poster, property_type)
        report = Report.objects.create(
            listing=listing,
            reporter=seeker,
            reason=ReportReason.PAY_BEFORE_VIEWING,
        )
        for user in (seeker, poster):
            _auth_as(api_client, user)
            listed = api_client.get(reverse("admin-reports-list"))
            assert listed.status_code == status.HTTP_403_FORBIDDEN
            resolve = api_client.post(
                reverse("admin-reports-resolve", kwargs={"report_id": report.id}),
                {
                    "status": ReportStatus.WARNED,
                    "reason": "Only administrators may apply enforcement.",
                },
                format="json",
            )
            assert resolve.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestAdminListingPermissions:
    def test_non_admin_forbidden_on_listing_moderation(
        self, api_client, poster, property_type, seeker
    ):
        listing = _pending(poster, property_type)
        for user in (seeker, poster):
            _auth_as(api_client, user)
            pending = api_client.get(reverse("admin-listings-pending"))
            assert pending.status_code == status.HTTP_403_FORBIDDEN
            detail = api_client.get(
                reverse("admin-listings-detail", kwargs={"listing_id": listing.id})
            )
            assert detail.status_code == status.HTTP_403_FORBIDDEN
            approve = api_client.post(
                reverse("admin-listings-approve", kwargs={"listing_id": listing.id})
            )
            assert approve.status_code == status.HTTP_403_FORBIDDEN
            reject = api_client.post(
                reverse("admin-listings-reject", kwargs={"listing_id": listing.id}),
                {"reason": "Not enough photos"},
                format="json",
            )
            assert reject.status_code == status.HTTP_403_FORBIDDEN

    def test_staff_pending_queue_and_approve(
        self, api_client, poster, property_type, staff
    ):
        listing = _pending(poster, property_type)
        _auth_as(api_client, staff)
        pending = api_client.get(reverse("admin-listings-pending"))
        assert pending.status_code == status.HTTP_200_OK
        assert any(row["id"] == str(listing.id) for row in pending.data)

        detail = api_client.get(
            reverse("admin-listings-detail", kwargs={"listing_id": listing.id})
        )
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["id"] == str(listing.id)
        assert detail.data["status"] == ListingStatus.PENDING_REVIEW

        approved = api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing.id}),
            APPROVE_PAYLOAD,
            format="json",
        )
        assert approved.status_code == status.HTTP_200_OK
        assert approved.data["status"] == ListingStatus.PUBLISHED

    def test_staff_reject_pending_listing(
        self, api_client, poster, property_type, staff
    ):
        listing = _pending(poster, property_type)
        _auth_as(api_client, staff)
        rejected = api_client.post(
            reverse("admin-listings-reject", kwargs={"listing_id": listing.id}),
            {"reason": "Incomplete photos"},
            format="json",
        )
        assert rejected.status_code == status.HTTP_200_OK
        assert rejected.data["status"] == ListingStatus.REJECTED
        assert rejected.data["rejection_reason"] == "Incomplete photos"


@pytest.mark.django_db
class TestReportRestorePublicationGate:
    def test_takedown_revoke_blocks_report_restore_and_keeps_media_revoked(
        self, api_client, poster, property_type, seeker, staff
    ):
        from io import BytesIO

        from django.core.files.uploadedfile import SimpleUploadedFile
        from PIL import Image

        from apps.listings.models import ListingPhoto
        from apps.listings.services import publish_listing_media, resolve_report

        listing = _publish(poster, property_type)
        buf = BytesIO()
        Image.new("RGB", (8, 8), color=(10, 20, 30)).save(buf, format="PNG")
        photo = ListingPhoto(listing=listing, sort_order=0)
        from apps.core.media import normalize_public_image

        upload = SimpleUploadedFile("gate.png", buf.getvalue(), content_type="image/png")
        photo.quarantine_image.save("gate.upload", upload, save=False)
        upload.seek(0)
        photo.normalized_image.save(
            "gate.jpg", normalize_public_image(upload), save=False
        )
        photo.save()
        publish_listing_media(listing)
        photo.refresh_from_db()
        assert photo.published_image

        report = Report.objects.create(
            listing=listing,
            reporter=seeker,
            reason=ReportReason.FAKE_LISTING,
        )
        resolve_report(
            report,
            reviewer=staff,
            status=ReportStatus.TAKEN_DOWN,
            reason="Confirmed fake listing after review.",
        )
        listing.refresh_from_db()
        photo.refresh_from_db()
        assert listing.status == ListingStatus.ARCHIVED
        assert not photo.published_image

        poster.is_verified_poster = False
        poster.save(update_fields=["is_verified_poster"])

        with pytest.raises(ValueError, match="poster verification"):
            resolve_report(
                report,
                reviewer=staff,
                status=ReportStatus.RESTORED,
                reason="Attempting restore after verification revocation.",
            )
        listing.refresh_from_db()
        photo.refresh_from_db()
        assert listing.status == ListingStatus.ARCHIVED
        assert not photo.published_image
        report.refresh_from_db()
        assert report.status == ReportStatus.TAKEN_DOWN
        assert not ReportEnforcementEvent.objects.filter(
            report=report, action=ReportStatus.RESTORED
        ).exists()

    def test_successful_restore_records_immutable_enforcement_event(
        self, api_client, poster, property_type, seeker, staff
    ):
        from apps.listings.services import resolve_report

        listing = _publish(poster, property_type)
        report = Report.objects.create(
            listing=listing,
            reporter=seeker,
            reason=ReportReason.FAKE_LISTING,
        )
        resolve_report(
            report,
            reviewer=staff,
            status=ReportStatus.TAKEN_DOWN,
            reason="Temporary take-down pending clarification.",
        )
        resolve_report(
            report,
            reviewer=staff,
            status=ReportStatus.RESTORED,
            reason="Clarified; listing may return to public browse.",
        )
        listing.refresh_from_db()
        assert listing.status == ListingStatus.PUBLISHED
        event = ReportEnforcementEvent.objects.get(
            report=report, action=ReportStatus.RESTORED
        )
        assert event.actor_id == staff.id
        assert "Clarified" in event.reason
        with pytest.raises(RuntimeError, match="immutable"):
            event.reason = "tamper"
            event.save()
