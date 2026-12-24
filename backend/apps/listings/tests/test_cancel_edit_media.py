"""ADR-012: cancel-edit must regenerate the published derivative from normalized_image.

Reproducing test for the scenario found in a security review:

  Withdraw-to-draft clears published_image (revoke_listing_media) and queues
  the blob for deletion on transaction commit.  cancel_listing_edit used to
  restore the stale published_image name via _restore_photos_from_snapshot;
  when the blob was subsequently gone the public photo endpoint raised
  FileNotFoundError → 500.

  Fixes required (all three must land together):
  1. _restore_photos_from_snapshot never restores published_image.
  2. cancel_listing_edit calls publish_listing_media for a PUBLISHED restore,
     regenerating the derivative from normalized_image inside the same lock
     (ADR-012).
  3. safe_image_response catches FileNotFoundError and returns 404 instead of
     propagating a 500.
"""

from io import BytesIO

import pytest
from django.urls import reverse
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

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _auth_as(client, user):
    login = client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="media44.poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
        phone="+254711444001",
    )


@pytest.fixture
def published_listing(db, poster):
    """Published listing with one photo; normalized_image and published_image both set."""
    kind = PropertyType.objects.create(
        name="Media44 kind", slug="media44-kind", is_system=True
    )
    listing = Listing.objects.create(
        poster=poster,
        title="Cancel-edit media test",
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
    upload_bytes = buf.getvalue()

    from django.core.files.uploadedfile import SimpleUploadedFile

    upload = SimpleUploadedFile("ce.png", upload_bytes, content_type="image/png")
    photo = ListingPhoto(listing=listing, sort_order=0)
    photo.quarantine_image.save("ce.upload", upload, save=False)
    upload = SimpleUploadedFile("ce.png", upload_bytes, content_type="image/png")
    photo.normalized_image.save("ce.jpg", normalize_public_image(upload), save=False)
    photo.save()
    publish_listing_media(listing)
    return listing


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_cancel_edit_restores_deleted_public_blob(published_listing, poster):
    """
    A withdrawn photo comes back when the edit is cancelled (ADR-012).

    Withdraw sets published_image="" in the DB (revoke_listing_media) and queues
    the blob for deletion on commit.  We simulate production by manually deleting
    the blob from storage, then cancel-edit.  After the fix, cancel-edit must
    regenerate the derivative and the public photo endpoint must return 200.
    """
    listing = published_listing
    client = APIClient()
    _auth_as(client, poster)

    # Confirm photo has a published derivative before we start.
    photo_before = listing.photos.get()
    assert photo_before.published_image.name, "fixture must have published_image set"
    old_blob_name = photo_before.published_image.name

    # Withdraw to draft: revoke_listing_media clears published_image in the DB.
    res = client.patch(
        reverse("poster-listings-detail", args=[listing.id]),
        {"status": "draft"},
        format="json",
    )
    assert res.status_code == status.HTTP_200_OK

    # Verify revoke cleared the DB field.
    photo_before.refresh_from_db()
    assert not photo_before.published_image.name, "revoke_listing_media must clear published_image"

    # Simulate production: the lifecycle on_commit callback deleted the blob.
    storage = photo_before.normalized_image.storage
    if storage.exists(old_blob_name):
        storage.delete(old_blob_name)
    assert not storage.exists(old_blob_name), "blob must be gone to reproduce the 500"

    # normalized_image must still be present (it is never cleared by revoke).
    photo_before.refresh_from_db()
    assert photo_before.normalized_image.name, "normalized_image must survive withdrawal"
    assert storage.exists(photo_before.normalized_image.name)

    # --- cancel-edit ---
    res = client.post(reverse("poster-listings-cancel-edit", args=[listing.id]))
    assert res.status_code == status.HTTP_200_OK, res.data
    assert res.data["status"] == ListingStatus.PUBLISHED

    # The DB row must have a fresh published_image.
    photo_before.refresh_from_db()
    assert photo_before.published_image.name, (
        "cancel-edit must regenerate published_image (not restore deleted blob)"
    )

    # The public photo endpoint must return 200.
    anon = APIClient()
    photo_res = anon.get(
        reverse("public-listing-photo", args=[listing.id, photo_before.id])
    )
    assert photo_res.status_code == status.HTTP_200_OK, (
        f"expected 200 from public photo endpoint, got {photo_res.status_code}"
    )


@pytest.mark.django_db
def test_missing_published_blob_returns_404(published_listing):
    """
    When the published_image blob is missing out-of-band (storage gap), the
    public photo endpoint must return 404 instead of raising FileNotFoundError (500).
    """
    listing = published_listing
    photo = listing.photos.get()
    assert photo.published_image.name

    # Delete the blob out-of-band to simulate a storage gap.
    storage = photo.published_image.storage
    blob_name = photo.published_image.name
    storage.delete(blob_name)
    assert not storage.exists(blob_name), "blob must be gone"

    client = APIClient()
    res = client.get(
        reverse("public-listing-photo", args=[listing.id, photo.id])
    )
    assert res.status_code == status.HTTP_404_NOT_FOUND, (
        f"expected 404 for missing blob, got {res.status_code}"
    )


@pytest.mark.django_db
def test_cancel_edit_quota_accounting_correct(published_listing, poster):
    """
    After cancel-edit regenerates the derivative, byte quota must reflect the new
    blob.  ensure_listing_quota must not raise: regeneration stays within quota.
    """
    listing = published_listing
    client = APIClient()
    _auth_as(client, poster)

    client.patch(
        reverse("poster-listings-detail", args=[listing.id]),
        {"status": "draft"},
        format="json",
    )

    res = client.post(reverse("poster-listings-cancel-edit", args=[listing.id]))
    assert res.status_code == status.HTTP_200_OK, res.data

    photo = listing.photos.get()
    assert photo.published_image.name, "derivative regenerated; quota booking succeeded"
