"""PR-9.41: custom property types are moderated public text (FE-05)."""

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import Listing, PropertyType, PropertyTypeStatus

PW = "StrongPass123!"
SPAM_NAME = "Pay viewing fee to M-Pesa 0700000000"


def _client(user: User) -> APIClient:
    client = APIClient()
    login = client.post(
        reverse("auth-login"), {"email": user.email, "password": PW}, format="json"
    )
    assert login.status_code == status.HTTP_200_OK
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    return client


def _poster(email: str, *, verified: bool = False) -> User:
    return User.objects.create_user(
        email=email,
        password=PW,
        role=Role.POSTER,
        poster_type="agent",
        is_verified_poster=verified,
    )


@pytest.fixture
def ptype(db):
    return PropertyType.objects.create(name="Bedsitter", is_system=True)


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(email="admin@example.com", password=PW)


def _draft(client, ptype, **extra):
    response = client.post(
        reverse("poster-listings-list"),
        {
            "title": "x",
            "property_type_id": str(ptype.id),
            "rent_ksh": 1,
            "location_text": "Synthetic",
            **extra,
        },
        format="json",
    )
    assert response.status_code == status.HTTP_201_CREATED, response.data
    return response.data["id"]


def _public_names():
    response = APIClient().get(reverse("property-types-list"))
    assert response.status_code == status.HTTP_200_OK
    return response


@pytest.mark.django_db
def test_I_unverified_poster_cannot_inject_public_property_types(ptype):
    """Ported from test_I: 60 PATCHes must publish nothing and leak no created_by."""
    user = _poster("audit.spam@invalid.test")
    client = _client(user)
    listing_id = _draft(client, ptype)
    for _ in range(60):
        client.patch(
            reverse("poster-listings-detail", args=[listing_id]),
            {"custom_property_type_name": SPAM_NAME},
            format="json",
        )
    public = _public_names()
    assert [t for t in public.data if t["name"].startswith("Pay viewing fee")] == []
    assert all("created_by" not in t for t in public.data)
    assert PropertyType.objects.filter(name__startswith="Pay viewing fee").count() <= 1


@pytest.mark.django_db
def test_same_custom_name_repeated_creates_one_pending_row(ptype):
    client = _client(_poster("dup@example.com"))
    listing_id = _draft(client, ptype)
    for variant in ("Servant quarter", "  servant   QUARTER ", "Servant quarter"):
        response = client.patch(
            reverse("poster-listings-detail", args=[listing_id]),
            {"custom_property_type_name": variant},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
    rows = PropertyType.objects.filter(is_system=False)
    assert rows.count() == 1
    assert rows.get().status == PropertyTypeStatus.PENDING
    assert response.data["property_type"]["status"] == "pending"
    assert "created_by" not in response.data["property_type"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name",
    [SPAM_NAME, "Call 0712345678", "Pay via paybill 123", "visit www.example.com"],
)
def test_scanner_matching_custom_name_is_rejected(ptype, name):
    client = _client(_poster("scan@example.com"))
    listing_id = _draft(client, ptype)
    response = client.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": name},
        format="json",
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert not PropertyType.objects.filter(is_system=False).exists()
    create = client.post(
        reverse("poster-listings-list"),
        {
            "title": "y",
            "custom_property_type_name": name,
            "rent_ksh": 1,
            "location_text": "Synthetic",
        },
        format="json",
    )
    assert create.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_pending_cap_per_account(ptype):
    client = _client(_poster("cap@example.com"))
    cap = PropertyType.MAX_PENDING_PER_ACCOUNT
    for index in range(cap):
        listing_id = _draft(client, ptype)
        response = client.patch(
            reverse("poster-listings-detail", args=[listing_id]),
            {"custom_property_type_name": f"Cottage style {chr(97 + index)}"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK, response.data
    over_id = _draft(client, ptype)
    over = client.patch(
        reverse("poster-listings-detail", args=[over_id]),
        {"custom_property_type_name": "One too many"},
        format="json",
    )
    assert over.status_code == status.HTTP_400_BAD_REQUEST
    assert PropertyType.objects.filter(is_system=False).count() == cap
    # Renaming a listing's own pending type replaces it rather than adding one.
    rename = client.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": "Renamed style"},
        format="json",
    )
    assert rename.status_code == status.HTTP_200_OK
    assert PropertyType.objects.filter(is_system=False).count() == cap


@pytest.mark.django_db
def test_custom_type_patches_are_throttled(ptype):
    client = _client(_poster("thr@example.com"))
    listing_id = _draft(client, ptype)
    codes = {
        client.patch(
            reverse("poster-listings-detail", args=[listing_id]),
            {"custom_property_type_name": "Servant quarter"},
            format="json",
        ).status_code
        for _ in range(60)
    }
    assert status.HTTP_429_TOO_MANY_REQUESTS in codes
    # Ordinary edits without a custom type are not throttled by this scope.
    plain = client.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"title": "renamed"},
        format="json",
    )
    assert plain.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_other_posters_see_only_own_pending_type(ptype):
    owner = _client(_poster("owner@example.com"))
    other = _client(_poster("other@example.com"))
    listing_id = _draft(owner, ptype)
    owner.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": "Servant quarter"},
        format="json",
    )
    mine = owner.get(reverse("poster-property-types-list"))
    theirs = other.get(reverse("poster-property-types-list"))
    assert "Servant quarter" in [t["name"] for t in mine.data]
    assert "Servant quarter" not in [t["name"] for t in theirs.data]
    assert "Bedsitter" in [t["name"] for t in theirs.data]
    assert all("created_by" not in t for t in mine.data)
    # A second poster cannot attach to someone else's pending name.
    other_listing = _draft(other, ptype)
    clash = other.patch(
        reverse("poster-listings-detail", args=[other_listing]),
        {"custom_property_type_name": "servant quarter"},
        format="json",
    )
    assert clash.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_moderator_approval_publishes_type(ptype, staff):
    owner = _client(_poster("owner@example.com"))
    listing_id = _draft(owner, ptype)
    owner.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": "Servant quarter"},
        format="json",
    )
    pending = PropertyType.objects.get(is_system=False)
    assert "Servant quarter" not in [t["name"] for t in _public_names().data]

    poster_client = _client(User.objects.get(email="owner@example.com"))
    forbidden = poster_client.post(
        reverse("admin-property-types-approve", args=[pending.id])
    )
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN

    admin = _client(staff)
    queue = admin.get(reverse("admin-property-types-pending"))
    assert [t["name"] for t in queue.data] == ["Servant quarter"]
    approved = admin.post(reverse("admin-property-types-approve", args=[pending.id]))
    assert approved.status_code == status.HTTP_200_OK
    assert "Servant quarter" in [t["name"] for t in _public_names().data]
    assert all("created_by" not in t for t in _public_names().data)


@pytest.mark.django_db
def test_rejected_type_stays_hidden_and_unavailable(ptype, staff):
    owner = _client(_poster("owner@example.com"))
    listing_id = _draft(owner, ptype)
    owner.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": "Servant quarter"},
        format="json",
    )
    pending = PropertyType.objects.get(is_system=False)
    admin = _client(staff)
    rejected = admin.post(reverse("admin-property-types-reject", args=[pending.id]))
    assert rejected.status_code == status.HTTP_200_OK
    assert "Servant quarter" not in [t["name"] for t in _public_names().data]
    again = owner.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": "Servant quarter"},
        format="json",
    )
    assert again.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_listing_with_pending_type_cannot_be_approved_until_type_approved(ptype, staff):
    from apps.listings.models import ListingStatus
    from apps.listings.services import approve_listing

    owner = _poster("verified@example.com", verified=True)
    client = _client(owner)
    listing_id = _draft(client, ptype)
    client.patch(
        reverse("poster-listings-detail", args=[listing_id]),
        {"custom_property_type_name": "Servant quarter"},
        format="json",
    )
    Listing.objects.filter(pk=listing_id).update(status=ListingStatus.PENDING_REVIEW)
    checklist = {
        "photos_match_description": True,
        "rent_plausible": True,
        "location_matches_area": True,
        "visibility_correct": True,
    }
    listing = Listing.objects.get(pk=listing_id)
    with pytest.raises(ValueError, match="property type"):
        approve_listing(listing, reviewer=staff, checklist=checklist)
    PropertyType.objects.filter(is_system=False).update(
        status=PropertyTypeStatus.APPROVED
    )
    approve_listing(listing, reviewer=staff, checklist=checklist)


@pytest.mark.django_db
def test_public_endpoint_is_bounded_with_1000_types(ptype):
    PropertyType.objects.bulk_create(
        [
            PropertyType(
                name=f"Synthetic type {i:04d}",
                normalized_name=f"synthetic type {i:04d}",
                slug=f"synthetic-type-{i:04d}",
                status=PropertyTypeStatus.APPROVED,
            )
            for i in range(1000)
        ]
    )
    response = _public_names()
    assert len(response.data) <= PropertyType.PUBLIC_LIST_CAP
    assert PropertyType.PUBLIC_LIST_CAP < 1000


@pytest.mark.django_db
def test_normalized_name_is_unique(ptype):
    from django.db import IntegrityError, transaction

    with pytest.raises(IntegrityError), transaction.atomic():
        PropertyType.objects.create(name="  BEDSITTER ", slug="other-slug")


def test_backfill_plan_merges_duplicates_and_classifies():
    from datetime import datetime, timezone

    from apps.listings.property_type_backfill import build_plan

    def at(day):
        return datetime(2026, 1, day, tzinfo=timezone.utc)

    rows = [
        ("sys", "Bedsitter", True, at(5)),
        ("dup-sys", "  bedsitter ", False, at(1)),
        ("used", "Servant quarter", False, at(3)),
        ("used-dup", "servant  QUARTER", False, at(2)),
        ("spam", "Pay viewing fee", False, at(4)),
    ]
    plan = build_plan(rows, published_type_ids=["used"])
    assert plan.status_by_id == {
        "sys": "system",
        "used": "approved",
        "spam": "pending",
    }
    assert plan.merge_into == {"dup-sys": "sys", "used-dup": "used"}


@pytest.mark.django_db
def test_backfill_dry_run_command_changes_nothing(ptype, capsys):
    from django.core.management import call_command

    PropertyType.objects.create(
        name="Servant quarter", status=PropertyTypeStatus.PENDING
    )
    before = PropertyType.objects.count()
    call_command("property_type_backfill_dry_run")
    out = capsys.readouterr().out
    assert "types scanned: 2" in out
    assert PropertyType.objects.count() == before
