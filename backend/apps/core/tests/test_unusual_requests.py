"""Search values that no form sends get a normal answer, not a server error."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import Listing, ListingStatus, ListingVisibility, PropertyType

HUGE = "9" * 30

pytestmark = pytest.mark.django_db


def client_for(role=None) -> APIClient:
    client = APIClient(raise_request_exception=False)
    if role == Role.ADMIN:
        user = User.objects.create_superuser(email="a@example.com", password="Password123!")
    elif role:
        user = User.objects.create_user(
            email=f"{role}@example.com", password="Password123!", role=role
        )
    if role:
        client.force_authenticate(user)
    return client


@pytest.mark.parametrize(
    ("role", "route", "field"),
    [
        (None, "public-listings-list", "location"),
        (None, "public-listings-list", "property_type"),
        (None, "public-listings-list", "verification_badge"),
        (Role.SCOUT, "scout-brief-list", "stage"),
        (Role.ADMIN, "admin-listings-published", "query"),
        (Role.ADMIN, "admin-disclosure-subjects", "query"),
    ],
)
def test_a_null_character_is_refused(role, route, field):
    answer = client_for(role).get(reverse(route), {field: "abc\x00def"})
    assert answer.status_code == 400
    assert answer.json() == {"detail": "The address contains a character that is not allowed."}


@pytest.mark.parametrize(
    ("role", "route"), [(None, "public-listings-list"), (Role.ADMIN, "admin-reports-list")]
)
def test_a_page_far_past_the_end_is_empty(role, route):
    answer = client_for(role).get(reverse(route), {"page": HUGE})
    assert answer.status_code == 200
    assert answer.json()["results"] == []


def test_a_feature_with_a_repeated_name_can_be_searched():
    staff = client_for(Role.ADMIN)
    first, second = (
        staff.post(reverse("admin-utilities-create"), {"label": "Roof garden"}, format="json").json()
        for _ in range(2)
    )
    assert first["key"] != second["key"]
    poster = User.objects.create_user(
        email="poster@example.com",
        password="Password123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )
    kind = PropertyType.objects.create(name="Loft", slug="loft", is_system=True)
    for title, feature in (("One", first), ("Two", second)):
        Listing.objects.create(
            poster=poster,
            title=title,
            property_type=kind,
            location_text="Kilimani",
            rent_ksh=30000,
            bedrooms=1,
            visibility=ListingVisibility.GENERAL,
            status=ListingStatus.PUBLISHED,
            utilities={feature["key"]: True},
        )
    answer = client_for().get(reverse("public-listings-list"), {"utilities": second["key"]})
    assert answer.status_code == 200
    assert [home["title"] for home in answer.json()["results"]] == ["Two"]


@pytest.mark.parametrize(
    "must_haves",
    [{"wi\x00fi": True}, {"notes": "quiet\x00"}, {"areas": ["Kilimani", "a\x00b"]}],
)
def test_a_null_character_inside_a_brief_is_refused(must_haves):
    answer = client_for(Role.SEEKER).post(
        reverse("seeker-brief-list-create"),
        {
            "budget_min_ksh": 10000,
            "budget_max_ksh": 20000,
            "preferred_areas": "Kilimani",
            "must_haves": must_haves,
        },
        format="json",
    )
    assert answer.status_code == 400
    assert answer.json() == {"must_haves": ["Null characters are not allowed."]}


def test_a_null_character_in_the_features_of_a_home_is_refused():
    poster = User.objects.create_user(
        email="poster@example.com",
        password="Password123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )
    kind = PropertyType.objects.create(name="Loft", slug="loft", is_system=True)
    client = APIClient(raise_request_exception=False)
    client.force_authenticate(poster)
    answer = client.post(
        reverse("poster-listings-list"),
        {
            "title": "A bright loft",
            "property_type_id": str(kind.id),
            "location_text": "Kilimani",
            "rent_ksh": 30000,
            "bedrooms": 1,
            "visibility": "general",
            "utilities": {"wi\x00fi": True},
        },
        format="json",
    )
    assert answer.status_code == 400
    assert answer.json() == {"utilities": ["Null characters are not allowed."]}


def test_a_null_character_in_a_new_property_type_is_refused():
    answer = client_for(Role.ADMIN).post(
        reverse("admin-property-types-create"), {"name": "Lo\x00ft"}, format="json"
    )
    assert answer.status_code == 400
