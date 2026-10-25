from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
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


def _png(name: str = "chat.png") -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (8, 8), color=(10, 80, 40)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker-chat@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="scout-chat@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
    )


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="poster-chat@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )


@pytest.fixture
def unassigned_brief(seeker):
    return ScoutBrief.objects.create(
        client=seeker,
        budget_min_ksh=10000,
        budget_max_ksh=20000,
        preferred_areas="Kilimani",
        current_stage=ScoutStage.BRIEF,
    )


@pytest.fixture
def assigned_brief(unassigned_brief, scout):
    unassigned_brief.assigned_scout = scout
    unassigned_brief.current_stage = ScoutStage.SCOUTING
    unassigned_brief.save(
        update_fields=["assigned_scout", "current_stage", "updated_at"]
    )
    return unassigned_brief


@pytest.mark.django_db
class TestBriefChat:
    def test_unassigned_returns_404(self, api_client, seeker, unassigned_brief):
        _auth_as(api_client, seeker)
        url = reverse("brief-chat", kwargs={"brief_id": unassigned_brief.id})
        assert api_client.get(url).status_code == status.HTTP_404_NOT_FOUND
        assert (
            api_client.post(url, {"body": "hi"}, format="json").status_code
            == status.HTTP_404_NOT_FOUND
        )

    def test_poster_cannot_access(self, api_client, poster, assigned_brief):
        _auth_as(api_client, poster)
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        assert api_client.get(url).status_code == status.HTTP_404_NOT_FOUND

    def test_seeker_and_scout_exchange_messages(
        self, api_client, seeker, scout, poster, assigned_brief
    ):
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})

        _auth_as(api_client, seeker)
        created = api_client.post(
            url, {"body": "Hello scout 👋"}, format="json"
        )
        assert created.status_code == status.HTTP_201_CREATED
        assert created.data["kind"] == "text"
        assert "👋" in created.data["body"]
        first_id = created.data["id"]

        reply = api_client.post(
            url,
            {"body": "Following up", "reply_to": first_id},
            format="json",
        )
        assert reply.status_code == status.HTTP_201_CREATED
        assert reply.data["reply_to"]["id"] == first_id

        stage_note_reply = api_client.post(
            url,
            {
                "body": "About the brief note",
                "quote_body": "Housing brief submitted.",
                "quote_from": seeker.email,
            },
            format="json",
        )
        assert stage_note_reply.status_code == status.HTTP_201_CREATED
        assert stage_note_reply.data["reply_to"]["body"] == "Housing brief submitted."
        assert stage_note_reply.data["reply_to"]["sender_email"] == seeker.email

        loc = api_client.post(
            url,
            {
                "kind": "location",
                "lat": "-1.2921",
                "lng": "36.8219",
                "location_label": "CBD",
            },
            format="json",
        )
        assert loc.status_code == status.HTTP_201_CREATED
        assert loc.data["kind"] == "location"

        img = api_client.post(
            url,
            {"kind": "image", "file": _png()},
            format="multipart",
        )
        assert img.status_code == status.HTTP_201_CREATED
        assert img.data["has_attachment"] is True
        file_url = reverse(
            "brief-chat-file",
            kwargs={"brief_id": assigned_brief.id, "message_id": img.data["id"]},
        )
        assert api_client.get(file_url).status_code == status.HTTP_200_OK

        _auth_as(api_client, scout)
        polled = api_client.get(url)
        assert polled.status_code == status.HTTP_200_OK
        assert len(polled.data) >= 4
        after = api_client.get(url, {"after": first_id})
        assert after.status_code == status.HTTP_200_OK
        assert all(m["id"] != first_id for m in after.data)

        scout_msg = api_client.post(
            url, {"body": "Free at 3pm"}, format="json"
        )
        assert scout_msg.status_code == status.HTTP_201_CREATED

        _auth_as(api_client, poster)
        assert api_client.get(file_url).status_code == status.HTTP_404_NOT_FOUND
