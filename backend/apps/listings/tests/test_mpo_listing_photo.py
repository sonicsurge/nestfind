"""PR-9.64 (NF-SEC-067): MPO listing photos are accepted and stored as single-frame JPEG."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.tests.mpo_helpers import assert_single_frame_clean_jpeg, mpo_jpeg
from apps.listings.models import Listing, ListingPhoto, ListingStatus, PropertyType

PW = "MpoSynthetic!2026-pw"


@pytest.mark.django_db
@pytest.mark.parametrize("orientation", [None, 6])
def test_NFSEC067_listing_mpo_accepted(orientation):
    poster = User.objects.create_user(
        email="mpo.lposter@example.invalid", password=PW, role=Role.POSTER,
        poster_type="landlord", is_verified_poster=True,
    )
    ptype = PropertyType.objects.create(name="MpoType", slug="mpo-type", is_system=True)
    listing = Listing.objects.create(
        poster=poster, title="Draft", property_type=ptype, rent_ksh=1,
        location_text="x", status=ListingStatus.DRAFT,
    )
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": poster.email, "password": PW}, format="json")
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    r = c.post(
        reverse("poster-listings-photos", args=[listing.id]),
        {"image": mpo_jpeg("l.jpg", orientation=orientation)},
        format="multipart",
    )
    assert r.status_code == 201, r.content
    photo = ListingPhoto.objects.get(listing=listing)
    with photo.quarantine_image.open("rb") as fh:
        assert_single_frame_clean_jpeg(fh.read(), "listing original")
    with photo.normalized_image.open("rb") as fh:
        assert_single_frame_clean_jpeg(fh.read(), "listing derivative")
