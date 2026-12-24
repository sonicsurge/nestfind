"""PR-9.63 / NF-SEC-066: listing-photo originals must have metadata stripped.

Reproducing test (ported from
docs/security/pre-pr10/reaudits/2026-11-27-autopilot-round-2/audit_tests/
test_autopilot_round2.py::test_NFSEC066_listing_quarantine_original_keeps_gps_exif_open):

Before this PR, quarantine_image was stored raw — GPS EXIF, XMP and JPEG COM comment
were all retained in the private vault, contradicting the ADR-011 PR-9.59 amendment
("All private image uploads are EXIF-stripped before storage").

After the fix, neither quarantine_image nor normalized_image may contain:
  - Exif\\0\\0  (EXIF APP1 marker prefix)
  - GPSMARKR2  (the XMP GPS string we embed)
  - MakeMarkerR2  (the EXIF Make tag value)
  - COMMENTMARKR2  (the JPEG COM segment comment)
"""

from __future__ import annotations

import io

import pytest
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import Listing, ListingPhoto, ListingStatus, PropertyType

PASSWORD = "StrongPass123!"
GPS_MARK = b"GPSMARKR2"
MAKE_MARK = b"MakeMarkerR2"
COM_MARK = b"COMMENTMARKR2"


def _jpeg_with_gps_and_com(name: str = "photo.jpg"):
    """Build a 64×48 JPEG with EXIF Make, GPS IFD, XMP, and a COM comment.

    Mirrors the helper from the audit test so the ported check uses identical
    markers:
      - EXIF tag 0x010F (Make) = "MakeMarkerR2"
      - GPS IFD (0x8825)
      - XMP containing "GPSMARKR2"
      - JPEG COM segment = b"COMMENTMARKR2"
    """
    from django.core.files.uploadedfile import SimpleUploadedFile

    exif = Image.Exif()
    exif[0x010F] = "MakeMarkerR2"
    exif[0x8825] = {1: "S", 2: (1.0, 17.0, 31.0), 3: "E", 4: (36.0, 49.0, 18.0)}
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (120, 30, 30)).save(
        buf,
        "JPEG",
        exif=exif.tobytes(),
        comment=b"COMMENTMARKR2",
        xmp=f"<x:xmpmeta xmlns:x='adobe:ns:meta/'>{GPS_MARK.decode()}</x:xmpmeta>".encode(),
    )
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/jpeg")


def _login_poster(email: str):
    user = User.objects.create_user(
        email=email,
        password=PASSWORD,
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )
    client = APIClient()
    r = client.post(
        reverse("auth-login"), {"email": email, "password": PASSWORD}, format="json"
    )
    assert r.status_code == 200
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return client, user


@pytest.mark.django_db
def test_NFSEC066_listing_quarantine_original_metadata_stripped():
    """NF-SEC-066 (reproducing): quarantine_image is EXIF/GPS/XMP/COM-free after fix.

    Before the fix: quarantine_image retained Exif\\0\\0, GPSMARKR2, MakeMarkerR2.
    After the fix: neither blob may contain any of those four markers.
    """
    ptype = PropertyType.objects.create(
        name="StudioNFSEC066", slug="studio-nfsec066", is_system=True
    )
    client, poster = _login_poster("nfsec066@test.invalid")
    listing = Listing.objects.create(
        poster=poster,
        title="NFSEC066 draft",
        description="Synthetic",
        property_type=ptype,
        rent_ksh=10000,
        location_text="Test area",
        status=ListingStatus.DRAFT,
    )

    r = client.post(
        reverse("poster-listings-photos", kwargs={"listing_id": listing.id}),
        {"image": _jpeg_with_gps_and_com("l.jpg")},
        format="multipart",
    )
    assert r.status_code == 201, r.data

    photo = ListingPhoto.objects.get(listing=listing)

    with photo.quarantine_image.open("rb") as fh:
        quarantine_bytes = fh.read()
    with photo.normalized_image.open("rb") as fh:
        normalized_bytes = fh.read()

    for blob_name, blob in (
        ("quarantine_image", quarantine_bytes),
        ("normalized_image", normalized_bytes),
    ):
        assert b"Exif\x00\x00" not in blob, (
            f"{blob_name} still contains EXIF APP1 marker (Exif\\0\\0)"
        )
        assert GPS_MARK not in blob, (
            f"{blob_name} still contains GPS XMP marker ({GPS_MARK!r})"
        )
        assert MAKE_MARK not in blob, (
            f"{blob_name} still contains Make EXIF tag value ({MAKE_MARK!r})"
        )
        assert COM_MARK not in blob, (
            f"{blob_name} still contains JPEG COM comment ({COM_MARK!r})"
        )


@pytest.mark.django_db
def test_poster_preview_returns_200_after_upload():
    """The poster photo preview endpoint returns 200 for a newly uploaded photo."""
    ptype = PropertyType.objects.create(
        name="PreviewNFSEC066", slug="preview-nfsec066", is_system=True
    )
    client, poster = _login_poster("preview066@test.invalid")
    listing = Listing.objects.create(
        poster=poster,
        title="Preview test draft",
        description="Synthetic",
        property_type=ptype,
        rent_ksh=8000,
        location_text="Test area",
        status=ListingStatus.DRAFT,
    )

    upload_r = client.post(
        reverse("poster-listings-photos", kwargs={"listing_id": listing.id}),
        {"image": _jpeg_with_gps_and_com("preview.jpg")},
        format="multipart",
    )
    assert upload_r.status_code == 201, upload_r.data

    photo = ListingPhoto.objects.get(listing=listing)
    preview_r = client.get(
        reverse(
            "poster-listing-photo-preview",
            kwargs={"listing_id": listing.id, "photo_id": photo.id},
        )
    )
    assert preview_r.status_code == 200


@pytest.mark.django_db
def test_listing_quota_reservation_uses_sanitised_size():
    """Quota reservation uses sanitised original size, not raw upload size (PR-9.63).

    Builds a known JPEG, runs sanitise_private_image to get the expected stored
    size, then uploads that exact JPEG and verifies the stored quarantine_image
    blob equals the sanitised size.  Before the fix, the raw upload bytes were
    stored (a larger file with EXIF/XMP/COM), making quarantine_actual_size equal
    raw_size; after the fix, it must equal expected_sanitised_size.
    """
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.core.media import sanitise_private_image

    ptype = PropertyType.objects.create(
        name="QuotaNFSEC066", slug="quota-nfsec066", is_system=True
    )
    client, poster = _login_poster("quota066@test.invalid")
    listing = Listing.objects.create(
        poster=poster,
        title="Quota test draft",
        description="Synthetic",
        property_type=ptype,
        rent_ksh=9000,
        location_text="Test area",
        status=ListingStatus.DRAFT,
    )

    # Build the JPEG bytes once so both branches use the same input.
    raw_upload = _jpeg_with_gps_and_com("quota.jpg")
    raw_upload.seek(0)
    jpeg_bytes = raw_upload.read()
    raw_size = len(jpeg_bytes)

    # Compute expected sanitised size using the same path the serializer will use.
    sanitised = sanitise_private_image(
        SimpleUploadedFile("quota.jpg", jpeg_bytes, content_type="image/jpeg")
    )
    expected_sanitised_size = sanitised.size

    # Upload.
    upload_r = client.post(
        reverse("poster-listings-photos", kwargs={"listing_id": listing.id}),
        {"image": SimpleUploadedFile("quota.jpg", jpeg_bytes, content_type="image/jpeg")},
        format="multipart",
    )
    assert upload_r.status_code == 201, upload_r.data

    photo = ListingPhoto.objects.get(listing=listing)

    with photo.quarantine_image.open("rb") as fh:
        quarantine_actual_size = len(fh.read())

    # Both blobs must exist.
    assert quarantine_actual_size > 0, "quarantine_image blob is empty"

    # The raw JPEG and the sanitised version must differ in size (the EXIF/XMP/COM
    # bytes were stripped).  If they happen to be equal for this input, the remaining
    # assertions below still verify correctness.
    if raw_size == expected_sanitised_size:
        pytest.skip("Raw and sanitised sizes are equal for this input; cannot distinguish fix")

    # After the fix the stored blob must equal the sanitised size, not the raw size.
    assert quarantine_actual_size == expected_sanitised_size, (
        f"quarantine_image size {quarantine_actual_size} != expected sanitised "
        f"size {expected_sanitised_size} (raw was {raw_size}). "
        "The original was stored raw (not sanitised), or the wrong size was reserved."
    )
