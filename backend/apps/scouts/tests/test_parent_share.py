from datetime import timedelta
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.media import normalize_public_image
from apps.listings.models import (
    Listing,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    VerificationBadge,
)
from apps.listings.services import publish_listing_media
from apps.scouts.models import ScoutBrief, ScoutStage


def _png(name: str = "cover.png") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=(20, 120, 80)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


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
        email="seeker-share@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def other_seeker(db):
    return User.objects.create_user(
        email="other-seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="scout-share@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin-share@example.com",
        password="StrongPass123!",
    )


def _brief_payload(**overrides):
    data = {
        "budget_min_ksh": 15000,
        "budget_max_ksh": 25000,
        "preferred_areas": "Kilimani, South B",
        "must_haves": {"wifi": True},
        "move_in_date": "2026-10-01",
    }
    data.update(overrides)
    return data


SENSITIVE_KEYS = {
    "id",
    "client",
    "client_email",
    "assigned_scout",
    "assigned_scout_email",
    "service_fee_quoted_ksh",
    "service_fee_paid",
    "commission_amount_ksh",
    "commission_paid",
    "payment_allowed",
    "lease_confirmed",
}


@pytest.mark.django_db
class TestParentShare:
    def _create_brief(self, api_client, seeker):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED
        return created.data["id"]

    def test_create_view_revoke_share(self, api_client, seeker, scout, staff):
        brief_id = self._create_brief(api_client, seeker)

        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )

        _auth_as(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert create.status_code == status.HTTP_200_OK
        token = create.data["token"]
        assert token
        assert "/brief-share/" in create.data["url"]
        assert create.data["expires_at"]

        # Unauthenticated public GET
        api_client.credentials()
        public = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert public.status_code == status.HTTP_200_OK
        for key in SENSITIVE_KEYS:
            assert key not in public.data
        assert public.data["current_stage"] == ScoutStage.SCOUTING
        assert public.data["budget_min_ksh"] == 15000
        assert public.data["preferred_areas"] == "Kilimani, South B"
        assert public.data["scout"]["display_name"] == "scout-share"
        assert public.data["scout"]["photo_url"] is None
        assert "stage_notes" not in public.data
        assert public.data["guardian_update"] == ""
        assert public.data["guardian_update_text"] == ""
        assert "guardian_note" not in public.data
        # Internal stage notes, including assignment metadata, never leak.
        assert "scout-share@example.com" not in str(public.data)

        _auth_as(api_client, seeker)
        revoke = api_client.delete(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id})
        )
        assert revoke.status_code == status.HTTP_204_NO_CONTENT

        api_client.credentials()
        after = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert after.status_code == status.HTTP_404_NOT_FOUND

    def test_rotate_invalidates_old_token(self, api_client, seeker):
        brief_id = self._create_brief(api_client, seeker)
        first = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        old_token = first.data["token"]
        second = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        new_token = second.data["token"]
        assert new_token != old_token

        api_client.credentials()
        assert (
            api_client.get(
                reverse("public-brief-share", kwargs={"token": old_token})
            ).status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert (
            api_client.get(
                reverse("public-brief-share", kwargs={"token": new_token})
            ).status_code
            == status.HTTP_200_OK
        )

    def test_expired_token_404(self, api_client, seeker):
        brief_id = self._create_brief(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        token = create.data["token"]
        brief = ScoutBrief.objects.get(pk=brief_id)
        brief.share_expires_at = timezone.now() - timedelta(hours=1)
        brief.save(update_fields=["share_expires_at"])

        api_client.credentials()
        response = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_public_share_is_get_only(self, api_client, seeker):
        brief_id = self._create_brief(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        token = create.data["token"]
        url = reverse("public-brief-share", kwargs={"token": token})

        api_client.credentials()
        assert api_client.post(url, {}, format="json").status_code == (
            status.HTTP_405_METHOD_NOT_ALLOWED
        )
        assert api_client.patch(url, {}, format="json").status_code == (
            status.HTTP_405_METHOD_NOT_ALLOWED
        )
        assert api_client.delete(url).status_code == (
            status.HTTP_405_METHOD_NOT_ALLOWED
        )
        # Brief stage unchanged
        brief = ScoutBrief.objects.get(pk=brief_id)
        assert brief.current_stage == ScoutStage.BRIEF

    def test_non_owner_cannot_share(self, api_client, seeker, other_seeker):
        brief_id = self._create_brief(api_client, seeker)
        _auth_as(api_client, other_seeker)
        response = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_scout_cannot_use_seeker_share_endpoint(self, api_client, seeker, scout):
        brief_id = self._create_brief(api_client, seeker)
        _auth_as(api_client, scout)
        response = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_share_includes_linked_listing_cover_without_listing_id(
        self, api_client, seeker
    ):
        poster = User.objects.create_user(
            email="poster-share@example.com",
            password="StrongPass123!",
            role=Role.POSTER,
            poster_type="landlord",
            is_verified_poster=True,
        )
        property_type = PropertyType.objects.create(
            name="Studio", slug="studio-share", is_system=True
        )
        listing = Listing.objects.create(
            poster=poster,
            title="Shared cover loft",
            description="Has a photo",
            property_type=property_type,
            rent_ksh=19500,
            bedrooms=0,
            is_furnished=True,
            utilities={"wifi": True},
            location_text="Thika, Kiambu",
            visibility=ListingVisibility.GENERAL,
            verification_badge=VerificationBadge.VERIFIED_POSTER,
            status=ListingStatus.PUBLISHED,
        )
        source = _png()
        ListingPhoto.objects.create(
            listing=listing,
            quarantine_image=source,
            normalized_image=normalize_public_image(source),
            sort_order=0,
        )
        publish_listing_media(listing)

        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(
                must_haves={
                    "wifi": True,
                    "furnished": True,
                    "parking": False,
                    "mode": "seeker",
                    "listing_id": str(listing.id),
                    "listing_title": "[Seed] Shared cover loft",
                }
            ),
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED
        assert created.data["linked_listing"]["title"] == "[Seed] Shared cover loft"
        assert created.data["linked_listing"]["cover_url"]
        assert "/api/v1/listings/" in created.data["linked_listing"]["cover_url"]
        assert "listing_id" in (created.data["must_haves"] or {})

        brief_id = created.data["id"]
        share = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert share.status_code == status.HTTP_200_OK
        token = share.data["token"]

        api_client.credentials()
        public = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert public.status_code == status.HTTP_200_OK
        assert public.data["linked_listing"]["title"] == "[Seed] Shared cover loft"
        assert public.data["linked_listing"]["cover_url"]
        assert "listing_id" not in public.data["must_haves"]
        assert "listing_title" not in public.data["must_haves"]
        assert "mode" not in public.data["must_haves"]
        assert public.data["must_haves"] == {"wifi": True, "furnished": True}
