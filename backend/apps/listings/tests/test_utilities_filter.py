"""PR-9.66: the public ``utilities`` filter accepts only catalogue keys (NF-SEC-069)."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.content.models import UtilityOption
from apps.listings.models import (
    Listing,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    VerificationBadge,
)

PW = "StrongPass123!"


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="util.poster@example.test",
        password=PW,
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )


@pytest.fixture
def ptype(db):
    return PropertyType.objects.create(name="UtilType", slug="util-type", is_system=True)


def _published(poster, ptype, title, utilities):
    return Listing.objects.create(
        poster=poster,
        title=title,
        description="Synthetic",
        property_type=ptype,
        rent_ksh=10000,
        location_text="Synthetic area",
        visibility=ListingVisibility.GENERAL,
        verification_badge=VerificationBadge.VERIFIED_POSTER,
        status=ListingStatus.PUBLISHED,
        lat="-1.280000",
        lng="36.820000",
        utilities=utilities,
    )


def _client():
    client = APIClient()
    client.raise_request_exception = False
    return client


def _titles(response):
    data = response.json()
    rows = data["results"] if isinstance(data, dict) and "results" in data else data
    return {row["title"] for row in rows}


@pytest.mark.django_db
@pytest.mark.parametrize("lookup", ["has_keys", "has_any_keys", "contains", "isnull", "has_key"])
def test_public_utilities_filter_rejects_json_lookup_names(poster, ptype, lookup):
    _published(poster, ptype, "Audit unit", {"water": True})
    response = _client().get(reverse("public-listings-list"), {"utilities": lookup})
    assert response.status_code == 400
    assert "Invalid utilities filter." in response.content.decode()


@pytest.mark.django_db
def test_public_utilities_filter_rejects_unknown_key(poster, ptype):
    UtilityOption.objects.get_or_create(key="water", defaults={"label": "Water"})
    response = _client().get(reverse("public-listings-list"), {"utilities": "nonexistent"})
    assert response.status_code == 400


@pytest.mark.django_db
def test_public_utilities_filter_single_and_combined_keys(poster, ptype):
    UtilityOption.objects.get_or_create(key="water", defaults={"label": "Water"})
    UtilityOption.objects.get_or_create(key="wifi", defaults={"label": "WiFi"})
    _published(poster, ptype, "Water only", {"water": True})
    _published(poster, ptype, "Water and wifi", {"water": True, "wifi": True})
    url = reverse("public-listings-list")

    one = _client().get(url, {"utilities": "water"})
    assert one.status_code == 200
    assert _titles(one) == {"Water only", "Water and wifi"}

    both = _client().get(url + "?utilities=water&utilities=wifi")
    assert both.status_code == 200
    assert _titles(both) == {"Water and wifi"}

    wifi = _client().get(url, {"utilities": "wifi"})
    assert _titles(wifi) == {"Water and wifi"}


@pytest.mark.django_db
def test_public_utilities_filter_uses_runtime_catalogue(poster, ptype):
    UtilityOption.objects.filter(key="solar").delete()
    _published(poster, ptype, "Solar unit", {"solar": True})
    url = reverse("public-listings-list")
    assert _client().get(url, {"utilities": "solar"}).status_code == 400
    UtilityOption.objects.get_or_create(key="solar", defaults={"label": "Solar"})
    response = _client().get(url, {"utilities": "solar"})
    assert response.status_code == 200
    assert _titles(response) == {"Solar unit"}
