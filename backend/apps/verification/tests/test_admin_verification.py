import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import Listing, ListingStatus, PropertyType
from apps.verification.models import (
    VerificationApplication,
    VerificationDecisionAction,
    VerificationDecisionEvent,
    VerificationStatus,
)

APPROVAL_ATTESTATION = {
    "id_front_reviewed": True,
    "id_back_reviewed": True,
    "submitted_photo_compared": True,
    "identity_consistent": True,
}


@pytest.fixture
def api_client():
    return APIClient()


def _png(name: str = "doc.png") -> SimpleUploadedFile:
    output = io.BytesIO()
    Image.new("RGB", (2, 2), "white").save(output, format="PNG")
    return SimpleUploadedFile(
        name,
        output.getvalue(),
        content_type="image/png",
    )


def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="poster-verify@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker-verify@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin-verify@example.com",
        password="StrongPass123!",
    )


@pytest.fixture
def pending_app(poster):
    return VerificationApplication.objects.create(
        user=poster,
        id_front=_png("front.png"),
        id_back=_png("back.png"),
        selfie=_png("selfie.png"),
        status=VerificationStatus.PENDING,
    )


@pytest.mark.django_db
class TestAdminVerificationPermissions:
    def test_non_staff_forbidden(self, api_client, poster, seeker, pending_app):
        for user in (poster, seeker):
            _auth_as(api_client, user)
            assert (
                api_client.get(reverse("admin-verification-pending")).status_code
                == status.HTTP_403_FORBIDDEN
            )
            assert (
                api_client.get(
                    reverse(
                        "admin-verification-detail",
                        kwargs={"application_id": pending_app.id},
                    )
                ).status_code
                == status.HTTP_403_FORBIDDEN
            )
            assert (
                api_client.get(
                    reverse(
                        "admin-verification-file",
                        kwargs={
                            "application_id": pending_app.id,
                            "field": "id_front",
                        },
                    )
                ).status_code
                == status.HTTP_403_FORBIDDEN
            )


@pytest.mark.django_db
class TestAdminVerificationOps:
    def test_pending_list_detail_file_approve(
        self, api_client, staff, poster, pending_app
    ):
        _auth_as(api_client, staff)
        listed = api_client.get(reverse("admin-verification-pending"))
        assert listed.status_code == status.HTTP_200_OK
        assert any(row["id"] == str(pending_app.id) for row in listed.data)
        row = next(r for r in listed.data if r["id"] == str(pending_app.id))
        assert row["poster_email"] == poster.email
        assert row["has_id_front"] is True
        assert "id_front" not in row or not str(row.get("id_front", "")).startswith(
            "/"
        )

        detail = api_client.get(
            reverse(
                "admin-verification-detail",
                kwargs={"application_id": pending_app.id},
            )
        )
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["status"] == VerificationStatus.PENDING

        file_res = api_client.get(
            reverse(
                "admin-verification-file",
                kwargs={"application_id": pending_app.id, "field": "selfie"},
            )
        )
        assert file_res.status_code == status.HTTP_200_OK
        payload = b"".join(file_res.streaming_content)
        assert payload[:4] == b"\x89PNG"

        unknown = api_client.get(
            reverse(
                "admin-verification-file",
                kwargs={"application_id": pending_app.id, "field": "passport"},
            )
        )
        assert unknown.status_code == status.HTTP_404_NOT_FOUND

        incomplete = api_client.post(
            reverse(
                "admin-verification-approve",
                kwargs={"application_id": pending_app.id},
            ),
            {"attestation": {"id_front_reviewed": True}},
            format="json",
        )
        assert incomplete.status_code == status.HTTP_400_BAD_REQUEST
        pending_app.refresh_from_db()
        assert pending_app.status == VerificationStatus.PENDING

        approved = api_client.post(
            reverse(
                "admin-verification-approve",
                kwargs={"application_id": pending_app.id},
            ),
            {"attestation": APPROVAL_ATTESTATION},
            format="json",
        )
        assert approved.status_code == status.HTTP_200_OK
        assert approved.data["status"] == VerificationStatus.APPROVED
        poster.refresh_from_db()
        assert poster.is_verified_poster is True
        assert poster.is_student_verified is False

    def test_approve_with_letter_sets_student_verified(
        self, api_client, staff, poster
    ):
        app = VerificationApplication.objects.create(
            user=poster,
            id_front=_png("front.png"),
            id_back=_png("back.png"),
            selfie=_png("selfie.png"),
            approval_letter=_png("letter.png"),
            status=VerificationStatus.PENDING,
        )
        _auth_as(api_client, staff)
        approved = api_client.post(
            reverse(
                "admin-verification-approve",
                kwargs={"application_id": app.id},
            ),
            {"attestation": APPROVAL_ATTESTATION},
            format="json",
        )
        assert approved.status_code == status.HTTP_200_OK
        poster.refresh_from_db()
        assert poster.is_verified_poster is True
        assert poster.is_student_verified is True

    def test_reject_requires_notes(self, api_client, staff, pending_app, poster):
        _auth_as(api_client, staff)
        short = api_client.post(
            reverse(
                "admin-verification-reject",
                kwargs={"application_id": pending_app.id},
            ),
            {"notes": "no"},
            format="json",
        )
        assert short.status_code == status.HTTP_400_BAD_REQUEST

        rejected = api_client.post(
            reverse(
                "admin-verification-reject",
                kwargs={"application_id": pending_app.id},
            ),
            {"notes": "Blurry selfie"},
            format="json",
        )
        assert rejected.status_code == status.HTTP_200_OK
        assert rejected.data["status"] == VerificationStatus.REJECTED
        assert rejected.data["notes"] == "Blurry selfie"
        poster.refresh_from_db()
        assert poster.is_verified_poster is False

    def test_revoke_quarantines_published_listings_and_records_event(
        self, api_client, staff, poster, pending_app
    ):
        _auth_as(api_client, staff)
        approved = api_client.post(
            reverse(
                "admin-verification-approve",
                kwargs={"application_id": pending_app.id},
            ),
            {"attestation": APPROVAL_ATTESTATION},
            format="json",
        )
        assert approved.status_code == status.HTTP_200_OK
        property_type = PropertyType.objects.create(
            name="Verified bedsitter", slug="verified-bedsitter", is_system=True
        )
        listing = Listing.objects.create(
            poster=poster,
            title="Published listing",
            property_type=property_type,
            rent_ksh=10000,
            location_text="Synthetic area",
            status=ListingStatus.PUBLISHED,
        )

        revoked = api_client.post(
            reverse(
                "admin-verification-revoke",
                kwargs={"application_id": pending_app.id},
            ),
            {"reason": "Identity assurance withdrawn"},
            format="json",
        )
        assert revoked.status_code == status.HTTP_200_OK
        assert revoked.data["status"] == VerificationStatus.REVOKED
        poster.refresh_from_db()
        listing.refresh_from_db()
        assert poster.is_verified_poster is False
        assert listing.status == ListingStatus.ARCHIVED
        assert VerificationDecisionEvent.objects.filter(
            application=pending_app,
            action=VerificationDecisionAction.REVOKED,
        ).count() == 1
