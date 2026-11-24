"""Database and queue bounds that sit beside the atomic media quota (PR-9.33)."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User


@pytest.fixture
def api():
    return APIClient()


def _user(email, role):
    return User.objects.create_user(
        email=email,
        password="StrongPass123!",
        role=role,
        poster_type="landlord" if role == Role.POSTER else None,
    )


@pytest.mark.django_db
def test_public_distance_rejects_non_finite_values(api):
    for raw in ("NaN", "Infinity", "-Infinity", "1e9999"):
        response = api.get(reverse("public-listings-list"), {"max_distance_km": raw})
        assert response.status_code == 400, raw


@pytest.mark.django_db
def test_report_details_and_open_quota(api):
    poster = _user("bounds-poster@example.com", Role.POSTER)
    poster.is_verified_poster = True
    poster.save(update_fields=["is_verified_poster"])
    seeker = _user("bounds-seeker@example.com", Role.SEEKER)
    from apps.listings.models import Listing, ListingStatus, PropertyType

    property_type = PropertyType.objects.create(name="Room", slug="bounds-room")
    listing = Listing.objects.create(
        poster=poster,
        title="Room",
        property_type=property_type,
        rent_ksh=10000,
        location_text="Kilimani",
        status=ListingStatus.PUBLISHED,
    )
    api.force_authenticate(seeker)
    too_long = api.post(
        reverse("public-listings-report", kwargs={"listing_id": listing.id}),
        {"reason": "other", "details": "x" * 5000},
        format="json",
    )
    assert too_long.status_code == 400
    first = api.post(
        reverse("public-listings-report", kwargs={"listing_id": listing.id}),
        {"reason": "other", "details": "short"},
        format="json",
    )
    assert first.status_code == 201
    second = api.post(
        reverse("public-listings-report", kwargs={"listing_id": listing.id}),
        {"reason": "other", "details": "again"},
        format="json",
    )
    assert second.status_code == 201
    assert second.data["id"] == first.data["id"]
