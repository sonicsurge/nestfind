
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import Listing, ListingStatus, PropertyType
from apps.verification.models import VerificationApplication, VerificationStatus
from apps.verification.services import approve_application, reject_application
from apps.verification.storage import private_media_storage

APPROVAL_ATTESTATION = {
    "id_front_reviewed": True,
    "id_back_reviewed": True,
    "submitted_photo_compared": True,
    "identity_consistent": True,
}


@pytest.fixture
def api_client():
    return APIClient()



def _pdf(name: str = "letter.pdf") -> SimpleUploadedFile:
    from io import BytesIO

    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    buf = BytesIO()
    writer.write(buf)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="application/pdf")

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
        email="poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin@example.com",
        password="StrongPass123!",
    )


@pytest.mark.django_db
class TestVerificationApply:
    def test_poster_apply_pending(self, api_client, poster):
        _auth_as(api_client, poster)
        response = api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("front.png"),
                "id_back": _png("back.png"),
                "selfie": _png("selfie.png"),
            },
            format="multipart",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["status"] == VerificationStatus.PENDING
        assert VerificationApplication.objects.filter(user=poster).count() == 1

        status_res = api_client.get(reverse("verification-status"))
        assert status_res.status_code == status.HTTP_200_OK
        assert status_res.data["status"] == VerificationStatus.PENDING
        assert status_res.data["can_reapply"] is False
        assert status_res.data["is_verified_poster"] is False

    def test_seeker_forbidden(self, api_client, seeker):
        _auth_as(api_client, seeker)
        response = api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png(),
                "id_back": _png(),
                "selfie": _png(),
            },
            format="multipart",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_duplicate_pending_rejected(self, api_client, poster):
        _auth_as(api_client, poster)
        payload = {
            "id_front": _png("a.png"),
            "id_back": _png("b.png"),
            "selfie": _png("c.png"),
        }
        first = api_client.post(
            reverse("verification-apply"), payload, format="multipart"
        )
        assert first.status_code == status.HTTP_201_CREATED
        second = api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("d.png"),
                "id_back": _png("e.png"),
                "selfie": _png("f.png"),
            },
            format="multipart",
        )
        assert second.status_code == status.HTTP_400_BAD_REQUEST

    def test_pending_constraint_blocks_direct_race_bypass(self, poster):
        VerificationApplication.objects.create(
            user=poster,
            id_front=_png("front-a.png"),
            id_back=_png("back-a.png"),
            selfie=_png("selfie-a.png"),
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            VerificationApplication.objects.create(
                user=poster,
                id_front=_png("front-b.png"),
                id_back=_png("back-b.png"),
                selfie=_png("selfie-b.png"),
            )

    def test_reapply_after_reject(self, api_client, poster, staff):
        _auth_as(api_client, poster)
        apply = api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("a.png"),
                "id_back": _png("b.png"),
                "selfie": _png("c.png"),
            },
            format="multipart",
        )
        assert apply.status_code == status.HTTP_201_CREATED
        app = VerificationApplication.objects.get(user=poster)
        reject_application(app, reviewer=staff, notes="Blurry selfie")

        status_res = api_client.get(reverse("verification-status"))
        assert status_res.data["status"] == VerificationStatus.REJECTED
        assert status_res.data["can_reapply"] is True

        again = api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("a2.png"),
                "id_back": _png("b2.png"),
                "selfie": _png("c2.png"),
            },
            format="multipart",
        )
        assert again.status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
class TestVerificationApprove:
    def test_approve_sets_verified_poster(self, api_client, poster, staff):
        _auth_as(api_client, poster)
        api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("a.png"),
                "id_back": _png("b.png"),
                "selfie": _png("c.png"),
            },
            format="multipart",
        )
        app = VerificationApplication.objects.get(user=poster)
        approve_application(app, reviewer=staff, attestation=APPROVAL_ATTESTATION)
        poster.refresh_from_db()
        assert poster.is_verified_poster is True
        assert poster.is_student_verified is False
        assert app.status == VerificationStatus.APPROVED or True
        app.refresh_from_db()
        assert app.status == VerificationStatus.APPROVED
        assert app.reviewer_attestation == APPROVAL_ATTESTATION
        assert app.attested_at is not None

    def test_letter_sets_student_verified(self, api_client, poster, staff):
        _auth_as(api_client, poster)
        api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("a.png"),
                "id_back": _png("b.png"),
                "selfie": _png("c.png"),
                "approval_letter": _pdf(),
            },
            format="multipart",
        )
        app = VerificationApplication.objects.get(user=poster)
        approve_application(app, reviewer=staff, attestation=APPROVAL_ATTESTATION)
        poster.refresh_from_db()
        assert poster.is_verified_poster is True
        assert poster.is_student_verified is True


@pytest.mark.django_db
class TestTrustStateReconciliation:
    def test_dry_run_then_apply_quarantines_unverified_poster_listing(
        self, poster, staff
    ):
        poster.is_verified_poster = True
        poster.save(update_fields=["is_verified_poster"])
        property_type = PropertyType.objects.create(
            name="Reconciliation bedsitter", slug="reconciliation-bedsitter", is_system=True
        )
        listing = Listing.objects.create(
            poster=poster,
            title="Synthetic inconsistent listing",
            property_type=property_type,
            rent_ksh=9000,
            location_text="Synthetic",
            status=ListingStatus.PUBLISHED,
        )

        call_command("reconcile_trust_state")
        poster.refresh_from_db()
        listing.refresh_from_db()
        assert poster.is_verified_poster is True
        assert listing.status == ListingStatus.PUBLISHED

        call_command("reconcile_trust_state", "--apply", "--actor-email", staff.email)
        poster.refresh_from_db()
        listing.refresh_from_db()
        assert poster.is_verified_poster is False
        assert listing.status == ListingStatus.ARCHIVED

    def test_letter_upgrade_after_id_only_approve(self, api_client, poster, staff):
        _auth_as(api_client, poster)
        api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("a.png"),
                "id_back": _png("b.png"),
                "selfie": _png("c.png"),
            },
            format="multipart",
        )
        app = VerificationApplication.objects.get(user=poster)
        approve_application(app, reviewer=staff, attestation=APPROVAL_ATTESTATION)
        poster.refresh_from_db()
        assert poster.is_verified_poster is True
        assert poster.is_student_verified is False

        upgrade = api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("a2.png"),
                "id_back": _png("b2.png"),
                "selfie": _png("c2.png"),
                "approval_letter": _pdf(),
            },
            format="multipart",
        )
        assert upgrade.status_code == status.HTTP_201_CREATED
        latest = (
            VerificationApplication.objects.filter(user=poster)
            .order_by("-created_at")
            .first()
        )
        approve_application(latest, reviewer=staff, attestation=APPROVAL_ATTESTATION)
        poster.refresh_from_db()
        assert poster.is_student_verified is True


STATUS_ALLOWED_KEYS = {
    "application_id",
    "status",
    "notes",
    "has_approval_letter",
    "reviewed_at",
    "created_at",
    "is_verified_poster",
    "is_student_verified",
    "can_reapply",
}


@pytest.mark.django_db
class TestPrivateMedia:
    def test_storage_url_empty(self):
        assert private_media_storage.url("anything.png") == ""

    def test_private_file_not_on_public_media_route(self, api_client, poster):
        _auth_as(api_client, poster)
        api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("front.png"),
                "id_back": _png("back.png"),
                "selfie": _png("selfie.png"),
            },
            format="multipart",
        )
        app = VerificationApplication.objects.get(user=poster)
        # Guessing a public media URL must not serve the file (no MEDIA_URL mount).
        guessed = f"/media/{app.id_front.name}"
        response = api_client.get(guessed)
        assert response.status_code == status.HTTP_404_NOT_FOUND

        # Storage path itself is not exposed via API status payload.
        status_res = api_client.get(reverse("verification-status"))
        body = status_res.content.decode()
        assert "private_media" not in body
        assert app.id_front.name not in body

    def test_status_payload_whitelist_no_file_urls(self, api_client, poster):
        _auth_as(api_client, poster)
        api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("front.png"),
                "id_back": _png("back.png"),
                "selfie": _png("selfie.png"),
            },
            format="multipart",
        )
        status_res = api_client.get(reverse("verification-status"))
        assert status_res.status_code == status.HTTP_200_OK
        assert set(status_res.data.keys()) == STATUS_ALLOWED_KEYS
        for key in ("id_front", "id_back", "selfie", "url", "path", "file"):
            assert key not in status_res.data

    def test_seeker_cannot_read_vault_via_public_media(
        self, api_client, poster, seeker
    ):
        _auth_as(api_client, poster)
        api_client.post(
            reverse("verification-apply"),
            {
                "id_front": _png("front.png"),
                "id_back": _png("back.png"),
                "selfie": _png("selfie.png"),
            },
            format="multipart",
        )
        app = VerificationApplication.objects.get(user=poster)
        api_client.credentials()
        _auth_as(api_client, seeker)
        response = api_client.get(f"/media/{app.id_front.name}")
        assert response.status_code == status.HTTP_404_NOT_FOUND
        # No public download endpoint for vault files.
        assert private_media_storage.url(app.id_front.name) == ""
