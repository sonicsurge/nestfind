"""PR-9.42 / FE-06: upload bounds for unverified posters (ADR-011 amendment)."""

from io import BytesIO
from types import SimpleNamespace

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core import media
from apps.listings.models import ListingPhoto, PropertyType

PASSWORD = "StrongPass123!"


def _png(size=(16, 16), name="photo.png") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", size, color=(20, 120, 80)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def _poster(email: str, *, verified: bool) -> User:
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        role=Role.POSTER,
        poster_type="agent",
        is_verified_poster=verified,
    )


def _draft(user: User):
    client = APIClient()
    login = client.post(
        reverse("auth-login"), {"email": user.email, "password": PASSWORD}, format="json"
    )
    assert login.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    ptype = PropertyType.objects.create(name="Bedsitter", slug="bedsitter", is_system=True)
    create = client.post(
        reverse("poster-listings-list"),
        {
            "title": "Synthetic bedsitter",
            "description": "Synthetic description for the upload bounds test.",
            "property_type_id": str(ptype.id),
            "rent_ksh": 10000,
            "bedrooms": 0,
            "is_furnished": True,
            "utilities": {"wifi": True},
            "location_text": "Nairobi",
            "visibility": "general",
        },
        format="json",
    )
    assert create.status_code == status.HTTP_201_CREATED, create.data
    return client, create.data["id"]


def _upload(client, listing_id, image):
    return client.post(
        reverse("poster-listings-photos", kwargs={"listing_id": listing_id}),
        {"image": image},
        format="multipart",
    )


@pytest.mark.django_db
def test_F_unverified_poster_photo_upload_is_forbidden():
    client, listing_id = _draft(_poster("unverified@example.com", verified=False))
    response = _upload(client, listing_id, _png())
    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data["detail"] == "Verify your account to add photos."
    assert ListingPhoto.objects.count() == 0


@pytest.mark.django_db
def test_verified_poster_photo_upload_still_works():
    client, listing_id = _draft(_poster("verified@example.com", verified=True))
    assert _upload(client, listing_id, _png()).status_code == status.HTTP_201_CREATED


@pytest.mark.django_db
def test_G_registration_login_without_email_proof_is_accepted_behaviour():
    """Option 2 keeps registration usable before email proof (documented, ADR-011)."""
    client = APIClient()
    register = client.post(
        reverse("auth-register"),
        {
            "email": "newposter@example.com",
            "password": PASSWORD,
            "role": "poster",
            "poster_type": "agent",
        },
        format="json",
    )
    assert register.status_code in (status.HTTP_201_CREATED, status.HTTP_202_ACCEPTED)
    login = client.post(
        reverse("auth-login"),
        {"email": "newposter@example.com", "password": PASSWORD},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_disk_floor_returns_503_without_writing(monkeypatch):
    client, listing_id = _draft(_poster("disk@example.com", verified=True))
    monkeypatch.setattr(
        media.shutil, "disk_usage", lambda _p: SimpleNamespace(free=1024)
    )
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        response = _upload(client, listing_id, _png())
    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert ListingPhoto.objects.count() == 0


@pytest.mark.django_db
def test_disk_floor_allows_upload_when_headroom_is_enough(monkeypatch):
    client, listing_id = _draft(_poster("room@example.com", verified=True))
    monkeypatch.setattr(
        media.shutil, "disk_usage", lambda _p: SimpleNamespace(free=10**12)
    )
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        response = _upload(client, listing_id, _png())
    assert response.status_code == status.HTTP_201_CREATED


def test_image_above_pixel_limit_rejected_before_full_decode(monkeypatch):
    buf = BytesIO()
    Image.new("L", (5000, 4000)).save(buf, format="PNG")  # 20 Mpx > 16 Mpx default
    loaded = []
    original = Image.Image.load

    def spy(self, *a, **kw):
        loaded.append(1)
        return original(self, *a, **kw)

    monkeypatch.setattr(Image.Image, "load", spy)
    with pytest.raises(media.MediaValidationError, match="too large"):
        media._validate_image(buf.getvalue())
    assert loaded == []
