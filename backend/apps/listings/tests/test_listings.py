from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.listings.models import (
    Listing,
    ListingModerationAction,
    ListingModerationEvent,
    ListingStatus,
    PropertyType,
)
from apps.universities.models import University


@pytest.fixture
def api_client():
    return APIClient()


def _png(name: str = "photo.png") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (16, 16), color=(20, 120, 80)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")



def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


APPROVE_PAYLOAD = {
    "checklist": {
        "photos_match_description": True,
        "rent_plausible": True,
        "location_matches_area": True,
        "visibility_correct": True,
    }
}


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )


@pytest.fixture
def verified_poster(db):
    return User.objects.create_user(
        email="verified@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin@example.com",
        password="StrongPass123!",
    )


@pytest.fixture
def property_type(db):
    return PropertyType.objects.create(name="Bedsitter", slug="bedsitter", is_system=True)


@pytest.fixture
def university(db):
    return University.objects.create(
        name="University of Nairobi",
        slug="university-of-nairobi",
        campus_lat="-1.2795",
        campus_lng="36.8163",
    )


def _create_draft(api_client, verified_poster, property_type, **extra):
    _auth_as(api_client, verified_poster)
    payload = {
        "title": "Test bedsitter",
        "description": "Near campus",
        "property_type_id": str(property_type.id),
        "rent_ksh": 10000,
        "bedrooms": 0,
        "is_furnished": True,
        "utilities": {"wifi": True},
        "location_text": "Nairobi",
        "visibility": "general",
        **extra,
    }
    response = api_client.post(reverse("poster-listings-list"), payload, format="json")
    assert response.status_code == status.HTTP_201_CREATED, response.data
    return response.data


@pytest.mark.django_db
class TestUniversities:
    def test_public_list_active_only(self, api_client, university):
        University.objects.create(
            name="Inactive U",
            slug="inactive-u",
            is_active=False,
        )
        response = api_client.get(reverse("universities-list"))
        assert response.status_code == status.HTTP_200_OK
        slugs = {row["slug"] for row in response.data}
        assert "university-of-nairobi" in slugs
        assert "inactive-u" not in slugs

    def test_admin_create(self, api_client, staff):
        _auth_as(api_client, staff)
        response = api_client.post(
            reverse("admin-universities-list"),
            {
                "name": "JKUAT",
                "slug": "jkuat",
                "campus_lat": "-1.0910",
                "campus_lng": "37.0140",
                "is_active": True,
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["slug"] == "jkuat"


@pytest.mark.django_db
class TestListingsFlow:
    def test_create_draft(self, api_client, verified_poster, property_type):
        data = _create_draft(api_client, verified_poster, property_type)
        assert data["status"] == ListingStatus.DRAFT
        assert Listing.objects.filter(pk=data["id"]).exists()

    def test_custom_property_type(self, api_client, verified_poster):
        _auth_as(api_client, verified_poster)
        response = api_client.post(
            reverse("poster-listings-list"),
            {
                "title": "Custom type listing",
                "custom_property_type_name": "Servant quarter",
                "rent_ksh": 8000,
                "location_text": "Kiambu",
                "visibility": "general",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["property_type"]["name"] == "Servant quarter"
        assert response.data["property_type"]["is_system"] is False
        assert PropertyType.objects.filter(
            name="Servant quarter", is_system=False
        ).exists()

    def test_unverified_cannot_submit(self, api_client, poster, property_type):
        _auth_as(api_client, poster)
        create = api_client.post(
            reverse("poster-listings-list"),
            {
                "title": "Draft only",
                "property_type_id": str(property_type.id),
                "rent_ksh": 9000,
                "location_text": "Town",
            },
            format="json",
        )
        assert create.status_code == status.HTTP_201_CREATED
        submit = api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": create.data["id"]})
        )
        assert submit.status_code == status.HTTP_403_FORBIDDEN

    def test_submit_approve_public(
        self, api_client, verified_poster, property_type, staff
    ):
        data = _create_draft(api_client, verified_poster, property_type)
        listing_id = data["id"]

        photo = api_client.post(
            reverse("poster-listings-photos", kwargs={"listing_id": listing_id}),
            {"image": _png()},
            format="multipart",
        )
        assert photo.status_code == status.HTTP_201_CREATED

        submit = api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        assert submit.status_code == status.HTTP_200_OK
        assert submit.data["status"] == ListingStatus.PENDING_REVIEW

        public_before = api_client.get(reverse("public-listings-list"))
        assert all(row["id"] != listing_id for row in public_before.data["results"])

        _auth_as(api_client, staff)
        approve = api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing_id}),
            APPROVE_PAYLOAD,
            format="json",
        )
        assert approve.status_code == status.HTTP_200_OK
        assert approve.data["status"] == ListingStatus.PUBLISHED
        assert approve.data["verification_badge"] == "verified_poster"

        api_client.credentials()
        public_after = api_client.get(reverse("public-listings-list"))
        assert any(row["id"] == listing_id for row in public_after.data["results"])

    def test_reject_listing(self, api_client, verified_poster, property_type, staff):
        data = _create_draft(api_client, verified_poster, property_type)
        listing_id = data["id"]
        api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        _auth_as(api_client, staff)
        reject = api_client.post(
            reverse("admin-listings-reject", kwargs={"listing_id": listing_id}),
            {"reason": "Photos unclear"},
            format="json",
        )
        assert reject.status_code == status.HTTP_200_OK
        assert reject.data["status"] == ListingStatus.REJECTED
        assert reject.data["rejection_reason"] == "Photos unclear"

    def test_obfuscated_contact_requires_audited_override(
        self, api_client, verified_poster, property_type, staff
    ):
        data = _create_draft(
            api_client,
            verified_poster,
            property_type,
            description="For viewings contact jane at example dot com.",
        )
        listing_id = data["id"]
        api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        _auth_as(api_client, staff)

        blocked = api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing_id}),
            APPROVE_PAYLOAD,
            format="json",
        )
        assert blocked.status_code == status.HTTP_400_BAD_REQUEST

        approved = api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing_id}),
            {**APPROVE_PAYLOAD, "override_reason": "Review confirms this is a non-contact test address."},
            format="json",
        )
        assert approved.status_code == status.HTTP_200_OK
        event = ListingModerationEvent.objects.get(listing_id=listing_id)
        assert event.action == ListingModerationAction.APPROVED_OVERRIDE
        assert "email" in event.finding_categories

    def test_photo_max_ten(self, api_client, verified_poster, property_type):
        data = _create_draft(api_client, verified_poster, property_type)
        listing_id = data["id"]
        for i in range(10):
            res = api_client.post(
                reverse("poster-listings-photos", kwargs={"listing_id": listing_id}),
                {"image": _png(f"p{i}.png")},
                format="multipart",
            )
            assert res.status_code == status.HTTP_201_CREATED
        overflow = api_client.post(
            reverse("poster-listings-photos", kwargs={"listing_id": listing_id}),
            {"image": _png("extra.png")},
            format="multipart",
        )
        assert overflow.status_code == status.HTTP_400_BAD_REQUEST

    def test_draft_not_in_public_list(
        self, api_client, verified_poster, property_type
    ):
        data = _create_draft(api_client, verified_poster, property_type)
        api_client.credentials()
        public = api_client.get(reverse("public-listings-list"))
        assert all(row["id"] != data["id"] for row in public.data["results"])
        assert all(
            row["status"] == ListingStatus.PUBLISHED for row in public.data["results"]
        )

    def test_trust_fields_and_published_unlock(
        self, api_client, verified_poster, property_type, staff
    ):
        from django.utils import timezone

        data = _create_draft(
            api_client,
            verified_poster,
            property_type,
            deposit_ksh=5000,
            advance_ksh=2000,
            caretaker_name="Jane",
            caretaker_phone="+254700000099",
            lat="-1.2800",
            lng="36.8170",
        )
        assert data["move_in_total"] == 17000
        assert data["caretaker_name"] == "Jane"
        listing_id = data["id"]
        api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing_id}),
            APPROVE_PAYLOAD,
            format="json",
        )
        _auth_as(api_client, verified_poster)
        unlock = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"viewing_scheduled_at": timezone.now().isoformat()},
            format="json",
        )
        assert unlock.status_code == status.HTTP_200_OK
        assert unlock.data["viewing_scheduled_at"] is not None

        offline = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.ARCHIVED},
            format="json",
        )
        assert offline.status_code == status.HTTP_200_OK
        assert offline.data["status"] == ListingStatus.ARCHIVED
        assert offline.data["viewing_scheduled_at"] is not None

        public = api_client.get(reverse("public-listings-list"))
        assert public.status_code == status.HTTP_200_OK
        assert all(row["id"] != listing_id for row in public.data["results"])

        restore = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.PUBLISHED},
            format="json",
        )
        assert restore.status_code == status.HTTP_200_OK
        assert restore.data["status"] == ListingStatus.PUBLISHED
        assert restore.data["viewing_scheduled_at"] is not None

        public_again = api_client.get(reverse("public-listings-list"))
        assert any(row["id"] == listing_id for row in public_again.data["results"])

        private_pin = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"viewing_scheduled_at": None},
            format="json",
        )
        assert private_pin.status_code == status.HTTP_200_OK
        assert private_pin.data["viewing_scheduled_at"] is None

        withdraw = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.DRAFT},
            format="json",
        )
        assert withdraw.status_code == status.HTTP_200_OK
        assert withdraw.data["status"] == ListingStatus.DRAFT
        assert withdraw.data["can_cancel_edit"] is True
        public_after_withdraw = api_client.get(reverse("public-listings-list"))
        assert all(
            row["id"] != listing_id
            for row in public_after_withdraw.data["results"]
        )
        retitle = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"title": "Edited after withdraw"},
            format="json",
        )
        assert retitle.status_code == status.HTTP_200_OK
        assert retitle.data["title"] == "Edited after withdraw"


@pytest.mark.django_db
class TestCancelEdit:
    def _publish(self, api_client, verified_poster, property_type, staff, **extra):
        data = _create_draft(
            api_client, verified_poster, property_type, **extra
        )
        listing_id = data["id"]
        api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing_id}),
            APPROVE_PAYLOAD,
            format="json",
        )
        _auth_as(api_client, verified_poster)
        return listing_id

    def test_cancel_restores_published_title_and_browse(
        self, api_client, verified_poster, property_type, staff
    ):
        data = _create_draft(
            api_client, verified_poster, property_type, title="Original title"
        )
        listing_id = data["id"]
        upload = api_client.post(
            reverse("poster-listings-photos", kwargs={"listing_id": listing_id}),
            {"image": _png("keep.png")},
            format="multipart",
        )
        assert upload.status_code == status.HTTP_201_CREATED
        original_photo_url = upload.data["url"]
        api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-listings-approve", kwargs={"listing_id": listing_id}),
            APPROVE_PAYLOAD,
            format="json",
        )
        _auth_as(api_client, verified_poster)

        withdraw = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.DRAFT},
            format="json",
        )
        assert withdraw.status_code == status.HTTP_200_OK
        assert withdraw.data["can_cancel_edit"] is True

        retitle = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"title": "Edited after withdraw"},
            format="json",
        )
        assert retitle.data["title"] == "Edited after withdraw"

        new_photo = api_client.post(
            reverse("poster-listings-photos", kwargs={"listing_id": listing_id}),
            {"image": _png("new.png")},
            format="multipart",
        )
        assert new_photo.status_code == status.HTTP_201_CREATED

        cancel = api_client.post(
            reverse(
                "poster-listings-cancel-edit", kwargs={"listing_id": listing_id}
            )
        )
        assert cancel.status_code == status.HTTP_200_OK, cancel.data
        assert cancel.data["status"] == ListingStatus.PUBLISHED
        assert cancel.data["title"] == "Original title"
        assert cancel.data["can_cancel_edit"] is False
        assert len(cancel.data["photos"]) == 1
        assert cancel.data["photos"][0]["url"] == original_photo_url

        public = api_client.get(reverse("public-listings-list"))
        assert any(row["id"] == listing_id for row in public.data["results"])

    def test_cancel_from_archived_stays_offline(
        self, api_client, verified_poster, property_type, staff
    ):
        listing_id = self._publish(
            api_client, verified_poster, property_type, staff
        )
        api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.ARCHIVED},
            format="json",
        )
        withdraw = api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.DRAFT},
            format="json",
        )
        assert withdraw.data["can_cancel_edit"] is True
        cancel = api_client.post(
            reverse(
                "poster-listings-cancel-edit", kwargs={"listing_id": listing_id}
            )
        )
        assert cancel.status_code == status.HTTP_200_OK
        assert cancel.data["status"] == ListingStatus.ARCHIVED
        public = api_client.get(reverse("public-listings-list"))
        assert all(row["id"] != listing_id for row in public.data["results"])

    def test_cancel_without_snapshot_fails(
        self, api_client, verified_poster, property_type
    ):
        data = _create_draft(api_client, verified_poster, property_type)
        cancel = api_client.post(
            reverse(
                "poster-listings-cancel-edit",
                kwargs={"listing_id": data["id"]},
            )
        )
        assert cancel.status_code == status.HTTP_400_BAD_REQUEST

    def test_submit_clears_snapshot_then_cancel_fails(
        self, api_client, verified_poster, property_type, staff
    ):
        listing_id = self._publish(
            api_client, verified_poster, property_type, staff
        )
        api_client.patch(
            reverse("poster-listings-detail", kwargs={"listing_id": listing_id}),
            {"status": ListingStatus.DRAFT},
            format="json",
        )
        submit = api_client.post(
            reverse("poster-listings-submit", kwargs={"listing_id": listing_id})
        )
        assert submit.status_code == status.HTTP_200_OK
        assert submit.data["status"] == ListingStatus.PENDING_REVIEW
        assert submit.data["can_cancel_edit"] is False
        cancel = api_client.post(
            reverse(
                "poster-listings-cancel-edit", kwargs={"listing_id": listing_id}
            )
        )
        assert cancel.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestSeedDemo:
    def test_seed_creates_published(self, api_client):
        call_command("seed_demo")
        published = Listing.objects.filter(status=ListingStatus.PUBLISHED)
        assert published.count() >= 3
        assert University.objects.filter(is_active=True).count() >= 4
        assert PropertyType.objects.filter(is_system=True).count() >= 5

        response = api_client.get(reverse("public-listings-list"))
        assert response.status_code == status.HTTP_200_OK
        assert len(response.data["results"]) >= 3
        assert all(
            row["status"] == ListingStatus.PUBLISHED for row in response.data["results"]
        )
