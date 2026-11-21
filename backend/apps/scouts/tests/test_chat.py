from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ChatMessage, ScoutBrief, ScoutStage, ScoutStageLog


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
            {
                "body": "Following up",
                "quote_source_type": "chat_message",
                "quote_source_id": first_id,
            },
            format="json",
        )
        assert reply.status_code == status.HTTP_201_CREATED
        assert reply.data["quote"]["source_type"] == "chat_message"
        assert reply.data["quote"]["body"] == "Hello scout 👋"

        stage_log = ScoutStageLog.objects.create(
            brief=assigned_brief,
            stage=ScoutStage.SCOUTING,
            notes="Housing brief submitted.",
            updated_by=scout,
        )
        stage_note_reply = api_client.post(
            url,
            {
                "body": "About the brief note",
                "quote_source_type": "stage_log",
                "quote_source_id": str(stage_log.id),
            },
            format="json",
        )
        assert stage_note_reply.status_code == status.HTTP_201_CREATED
        assert stage_note_reply.data["quote"]["body"] == "Housing brief submitted."
        assert stage_note_reply.data["quote"]["actor_email"] == scout.email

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

    def test_quote_references_are_authorized_and_server_derived(
        self, api_client, seeker, scout, assigned_brief
    ):
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        _auth_as(api_client, seeker)
        source = api_client.post(url, {"body": "Actual source"}, format="json")
        assert source.status_code == status.HTTP_201_CREATED

        spoofed = api_client.post(
            url,
            {
                "body": "Forged attribution",
                "quote_body": "Invented content",
                "quote_from": "staff@nestfind.test",
            },
            format="json",
        )
        assert spoofed.status_code == status.HTTP_400_BAD_REQUEST

        quoted = api_client.post(
            url,
            {
                "body": "Server-derived quote",
                "quote_source_type": "chat_message",
                "quote_source_id": source.data["id"],
            },
            format="json",
        )
        assert quoted.status_code == status.HTTP_201_CREATED
        assert quoted.data["quote"] == {
            "source_type": "chat_message",
            "state": "available",
            "body": "Actual source",
            "actor_email": seeker.email,
            "kind": "text",
        }

        other_brief = ScoutBrief.objects.create(
            client=seeker,
            assigned_scout=scout,
            budget_min_ksh=10000,
            budget_max_ksh=20000,
            preferred_areas="Westlands",
            current_stage=ScoutStage.SCOUTING,
        )
        other_url = reverse("brief-chat", kwargs={"brief_id": other_brief.id})
        cross_thread = api_client.post(
            other_url,
            {
                "body": "Wrong thread",
                "quote_source_type": "chat_message",
                "quote_source_id": source.data["id"],
            },
            format="json",
        )
        assert cross_thread.status_code == status.HTTP_400_BAD_REQUEST
        assert cross_thread.data["detail"] == "['quote source is not accessible in this brief.']"

    def test_deleted_quote_source_renders_unavailable_without_snapshot(
        self, api_client, seeker, assigned_brief
    ):
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        _auth_as(api_client, seeker)
        source = api_client.post(url, {"body": "Remove this source"}, format="json")
        quoted = api_client.post(
            url,
            {
                "body": "Response",
                "quote_source_type": "chat_message",
                "quote_source_id": source.data["id"],
            },
            format="json",
        )
        assert quoted.status_code == status.HTTP_201_CREATED
        ChatMessage.objects.get(pk=source.data["id"]).delete()

        messages = api_client.get(url)
        assert messages.status_code == status.HTTP_200_OK
        rendered = next(item for item in messages.data if item["id"] == quoted.data["id"])
        assert rendered["quote"] == {
            "source_type": "chat_message",
            "state": "unavailable",
            "body": "",
            "actor_email": None,
            "kind": "",
        }

    def test_reassigned_scout_loses_thread_access(self, api_client, seeker, scout, assigned_brief):
        _auth_as(api_client, seeker)
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        assert api_client.post(url, {"body": "Existing thread"}, format="json").status_code == status.HTTP_201_CREATED

        replacement = User.objects.create_user(
            email="replacement-scout@example.com",
            password="StrongPass123!",
            role=Role.SCOUT,
        )
        assigned_brief.assigned_scout = replacement
        assigned_brief.save(update_fields=["assigned_scout", "updated_at"])

        _auth_as(api_client, scout)
        assert api_client.get(url).status_code == status.HTTP_404_NOT_FOUND

    def test_chat_bounds_reject_oversize_and_bad_coordinates(
        self, api_client, seeker, assigned_brief
    ):
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        _auth_as(api_client, seeker)

        too_long = api_client.post(
            url, {"body": "x" * 2001}, format="json"
        )
        assert too_long.status_code == status.HTTP_400_BAD_REQUEST

        bad_lat = api_client.post(
            url,
            {
                "kind": "location",
                "lat": "91",
                "lng": "36.8",
                "location_label": "Too north",
            },
            format="json",
        )
        assert bad_lat.status_code == status.HTTP_400_BAD_REQUEST

        long_label = api_client.post(
            url,
            {
                "kind": "location",
                "lat": "-1.29",
                "lng": "36.82",
                "location_label": "L" * 121,
            },
            format="json",
        )
        assert long_label.status_code == status.HTTP_400_BAD_REQUEST

    def test_malformed_cursor_and_page_return_bounded_400(
        self, api_client, seeker, assigned_brief
    ):
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        _auth_as(api_client, seeker)
        assert (
            api_client.post(url, {"body": "anchor"}, format="json").status_code
            == status.HTTP_201_CREATED
        )

        bad_cursor = api_client.get(url, {"after": "not-a-uuid"})
        assert bad_cursor.status_code == status.HTTP_400_BAD_REQUEST
        assert bad_cursor.data == {"detail": "Malformed chat cursor."}

        missing_cursor = api_client.get(
            url, {"after": "00000000-0000-0000-0000-000000000000"}
        )
        assert missing_cursor.status_code == status.HTTP_400_BAD_REQUEST
        assert missing_cursor.data == {"detail": "Malformed chat cursor."}

        oversized_page = api_client.get(url, {"limit": "101"})
        assert oversized_page.status_code == status.HTTP_400_BAD_REQUEST
        assert "100" in str(oversized_page.data["detail"])

    def test_message_cap_per_brief(self, api_client, seeker, assigned_brief, monkeypatch):
        from apps.scouts import chat_services

        monkeypatch.setattr(chat_services, "CHAT_MAX_MESSAGES_PER_BRIEF", 2)
        url = reverse("brief-chat", kwargs={"brief_id": assigned_brief.id})
        _auth_as(api_client, seeker)
        assert (
            api_client.post(url, {"body": "one"}, format="json").status_code
            == status.HTTP_201_CREATED
        )
        assert (
            api_client.post(url, {"body": "two"}, format="json").status_code
            == status.HTTP_201_CREATED
        )
        capped = api_client.post(url, {"body": "three"}, format="json")
        assert capped.status_code == status.HTTP_400_BAD_REQUEST
        assert "maximum" in str(capped.data["detail"]).lower()
