from importlib import import_module

import pytest
from django.apps import apps as installed_apps
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.content.models import CopyBlock, LegalSection, UtilityOption
from apps.listings.models import (
    Listing,
    ListingStatus,
    ListingVisibility,
    PropertyType,
)


@pytest.fixture
def api_client():
    return APIClient()


def _auth(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.mark.django_db
def test_public_content_includes_seeded_copy_and_utilities(api_client):
    response = api_client.get(reverse("content-public"))
    assert response.status_code == status.HTTP_200_OK
    blocks = {row["key"]: row for row in response.data["blocks"]}
    assert blocks["landing.headline"]["text"].startswith("Find a home")
    assert blocks["privacy.retention_body"]["locked"] is True
    assert blocks["privacy.erasure_sentence"]["locked"] is True
    keys = [row["key"] for row in response.data["utilities"]]
    assert keys[:4] == ["wifi", "water", "power", "garbage"]
    pages = {row["page"] for row in response.data["sections"]}
    assert pages == {"terms", "privacy", "disclaimer"}


@pytest.mark.django_db
def test_anonymous_and_non_admin_cannot_write_copy(api_client):
    url = reverse("admin-content-detail", kwargs={"key": "landing.headline"})
    anonymous = api_client.patch(url, {"text": "Changed"}, format="json")
    assert anonymous.status_code == status.HTTP_401_UNAUTHORIZED

    seeker = User.objects.create_user(
        email="seeker-copy@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )
    _auth(api_client, seeker)
    denied = api_client.patch(url, {"text": "Changed"}, format="json")
    assert denied.status_code == status.HTTP_403_FORBIDDEN
    assert CopyBlock.objects.get(key="landing.headline").text.startswith("Find a home")


@pytest.mark.django_db
def test_admin_copy_save_is_public_and_locked_keys_reject(api_client):
    staff = User.objects.create_superuser(
        email="copy-admin@example.com",
        password="StrongPass123!",
    )
    _auth(api_client, staff)
    saved = api_client.patch(
        reverse("admin-content-detail", kwargs={"key": "landing.headline"}),
        {"text": "A home near campus."},
        format="json",
    )
    assert saved.status_code == status.HTTP_200_OK
    public = api_client.get(reverse("content-public"))
    blocks = {row["key"]: row["text"] for row in public.data["blocks"]}
    assert blocks["landing.headline"] == "A home near campus."

    locked = api_client.patch(
        reverse("admin-content-detail", kwargs={"key": "privacy.retention_body"}),
        {"text": "Retention is now one day."},
        format="json",
    )
    assert locked.status_code == status.HTTP_403_FORBIDDEN
    erasure = api_client.patch(
        reverse("admin-content-detail", kwargs={"key": "privacy.erasure_sentence"}),
        {"text": "Email support instead."},
        format="json",
    )
    assert erasure.status_code == status.HTTP_403_FORBIDDEN
    assert "90 days" in CopyBlock.objects.get(key="privacy.retention_body").text
    assert "POST /api/v1/auth/erasure/" in CopyBlock.objects.get(
        key="privacy.erasure_sentence"
    ).text


@pytest.mark.django_db
def test_admin_can_add_and_remove_only_new_sections(api_client):
    staff = User.objects.create_superuser(
        email="section-admin@example.com",
        password="StrongPass123!",
    )
    _auth(api_client, staff)
    seeded = LegalSection.objects.get(heading__key="terms.self_serve.heading")
    denied = api_client.delete(
        reverse("admin-content-section-detail", kwargs={"section_id": seeded.id})
    )
    assert denied.status_code == status.HTTP_403_FORBIDDEN

    created = api_client.post(
        reverse("admin-content-sections"),
        {"page": "terms", "heading": "House rules", "body": "Be honest in every brief."},
        format="json",
    )
    assert created.status_code == status.HTTP_201_CREATED
    assert created.data["removable"] is True
    public = api_client.get(reverse("content-public"))
    headings = [row["heading"] for row in public.data["sections"]]
    assert "House rules" in headings

    removed = api_client.delete(
        reverse(
            "admin-content-section-detail",
            kwargs={"section_id": created.data["id"]},
        )
    )
    assert removed.status_code == status.HTTP_204_NO_CONTENT
    public = api_client.get(reverse("content-public"))
    headings = [row["heading"] for row in public.data["sections"]]
    assert "House rules" not in headings


@pytest.mark.django_db
def test_admin_catalog_additions_are_public(api_client):
    staff = User.objects.create_superuser(
        email="catalog-admin@example.com",
        password="StrongPass123!",
    )
    poster = User.objects.create_user(
        email="catalog-poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )
    _auth(api_client, staff)

    created_type = api_client.post(
        reverse("admin-property-types-create"),
        {"name": "Garden cottage"},
        format="json",
    )
    assert created_type.status_code == status.HTTP_201_CREATED
    listed = api_client.get(reverse("property-types-list"))
    assert any(row["name"] == "Garden cottage" for row in listed.data)

    created_uni = api_client.post(
        reverse("admin-universities-list"),
        {"name": "Technical University of Kenya"},
        format="json",
    )
    assert created_uni.status_code == status.HTTP_201_CREATED
    universities = api_client.get(reverse("universities-list"))
    assert any(
        row["name"] == "Technical University of Kenya" for row in universities.data
    )

    created_utility = api_client.post(
        reverse("admin-utilities-create"),
        {"label": "Parking bay"},
        format="json",
    )
    assert created_utility.status_code == status.HTTP_201_CREATED
    assert created_utility.data["key"] == "parking_bay"
    content = api_client.get(reverse("content-public"))
    assert any(row["key"] == "parking_bay" for row in content.data["utilities"])

    property_type = PropertyType.objects.get(slug="garden-cottage")
    listing = Listing.objects.create(
        poster=poster,
        title="Cottage with parking",
        property_type=property_type,
        rent_ksh=18000,
        location_text="Kilimani",
        utilities={"parking_bay": True},
        visibility=ListingVisibility.GENERAL,
        status=ListingStatus.PUBLISHED,
    )
    matched = api_client.get(
        reverse("public-listings-list"),
        {"utilities": "parking_bay"},
    )
    assert matched.status_code == status.HTTP_200_OK
    assert [row["id"] for row in matched.data["results"]] == [str(listing.id)]

    many = api_client.get(
        reverse("public-listings-list"),
        {
            "utilities": [
                "wifi",
                "water",
                "power",
                "garbage",
                "parking_bay",
            ]
        },
    )
    assert many.status_code == status.HTTP_200_OK
    assert UtilityOption.objects.filter(key="parking_bay").exists()


@pytest.mark.django_db
def test_file_retention_text_is_corrected_unless_someone_edited_it():
    migration = import_module("apps.content.migrations.0002_correct_file_retention_text")
    block = CopyBlock.objects.get(key=migration.KEY)
    assert block.text == migration.NEW, "new databases must start with the correct text"

    for before, after in ((migration.OLD, migration.NEW), ("Edited.", "Edited.")):
        CopyBlock.objects.filter(pk=block.pk).update(text=before)
        migration.correct(installed_apps, None)
        block.refresh_from_db()
        assert block.text == after
