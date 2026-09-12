from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief, ScoutStage


@pytest.fixture
def api_client():
    return APIClient()


def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker-share@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def other_seeker(db):
    return User.objects.create_user(
        email="other-seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="scout-share@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin-share@example.com",
        password="StrongPass123!",
    )


def _brief_payload(**overrides):
    data = {
        "budget_min_ksh": 15000,
        "budget_max_ksh": 25000,
        "preferred_areas": "Kilimani, South B",
        "must_haves": {"wifi": True},
        "move_in_date": "2026-10-01",
    }
    data.update(overrides)
    return data


SENSITIVE_KEYS = {
    "id",
    "client",
    "client_email",
    "assigned_scout",
    "assigned_scout_email",
    "service_fee_quoted_ksh",
    "service_fee_paid",
    "commission_amount_ksh",
    "commission_paid",
    "payment_allowed",
    "lease_confirmed",
}


@pytest.mark.django_db
class TestParentShare:
    def _create_brief(self, api_client, seeker):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        assert created.status_code == status.HTTP_201_CREATED
        return created.data["id"]

    def test_create_view_revoke_share(self, api_client, seeker, scout, staff):
        brief_id = self._create_brief(api_client, seeker)

        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )

        _auth_as(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert create.status_code == status.HTTP_200_OK
        token = create.data["token"]
        assert token
        assert "/brief-share/" in create.data["url"]
        assert create.data["expires_at"]

        # Unauthenticated public GET
        api_client.credentials()
        public = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert public.status_code == status.HTTP_200_OK
        for key in SENSITIVE_KEYS:
            assert key not in public.data
        assert public.data["current_stage"] == ScoutStage.SCOUTING
        assert public.data["budget_min_ksh"] == 15000
        assert public.data["preferred_areas"] == "Kilimani, South B"
        assert public.data["scout"]["display_name"] == "scout-share"
        assert public.data["scout"]["photo_url"] is None
        assert "Housing brief submitted." in [
            n["notes"] for n in public.data["stage_notes"]
        ]
        # Assignment email line must not leak.
        for note in public.data["stage_notes"]:
            assert "scout-share@example.com" not in note["notes"]

        _auth_as(api_client, seeker)
        revoke = api_client.delete(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id})
        )
        assert revoke.status_code == status.HTTP_204_NO_CONTENT

        api_client.credentials()
        after = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert after.status_code == status.HTTP_404_NOT_FOUND

    def test_rotate_invalidates_old_token(self, api_client, seeker):
        brief_id = self._create_brief(api_client, seeker)
        first = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        old_token = first.data["token"]
        second = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        new_token = second.data["token"]
        assert new_token != old_token

        api_client.credentials()
        assert (
            api_client.get(
                reverse("public-brief-share", kwargs={"token": old_token})
            ).status_code
            == status.HTTP_404_NOT_FOUND
        )
        assert (
            api_client.get(
                reverse("public-brief-share", kwargs={"token": new_token})
            ).status_code
            == status.HTTP_200_OK
        )

    def test_expired_token_404(self, api_client, seeker):
        brief_id = self._create_brief(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        token = create.data["token"]
        brief = ScoutBrief.objects.get(pk=brief_id)
        brief.share_expires_at = timezone.now() - timedelta(hours=1)
        brief.save(update_fields=["share_expires_at"])

        api_client.credentials()
        response = api_client.get(
            reverse("public-brief-share", kwargs={"token": token})
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_public_share_is_get_only(self, api_client, seeker):
        brief_id = self._create_brief(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        token = create.data["token"]
        url = reverse("public-brief-share", kwargs={"token": token})

        api_client.credentials()
        assert api_client.post(url, {}, format="json").status_code == (
            status.HTTP_405_METHOD_NOT_ALLOWED
        )
        assert api_client.patch(url, {}, format="json").status_code == (
            status.HTTP_405_METHOD_NOT_ALLOWED
        )
        assert api_client.delete(url).status_code == (
            status.HTTP_405_METHOD_NOT_ALLOWED
        )
        # Brief stage unchanged
        brief = ScoutBrief.objects.get(pk=brief_id)
        assert brief.current_stage == ScoutStage.BRIEF

    def test_non_owner_cannot_share(self, api_client, seeker, other_seeker):
        brief_id = self._create_brief(api_client, seeker)
        _auth_as(api_client, other_seeker)
        response = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_scout_cannot_use_seeker_share_endpoint(self, api_client, seeker, scout):
        brief_id = self._create_brief(api_client, seeker)
        _auth_as(api_client, scout)
        response = api_client.post(
            reverse("seeker-brief-share", kwargs={"brief_id": brief_id}),
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN
