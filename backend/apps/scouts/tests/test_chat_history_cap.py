"""
PR-9.60 — Scout chat history cap at reassignment date.

Tests that a newly assigned scout only sees messages created on or after
their assignment date, while the client always sees the full history.
"""
from __future__ import annotations

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief, ScoutStage
from apps.scouts.services import assign_scout


@pytest.fixture
def api_client():
    return APIClient()


def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK, login.data
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="hist-cap-seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def scout_a(db):
    return User.objects.create_user(
        email="hist-cap-scout-a@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
        is_active=True,
    )


@pytest.fixture
def scout_b(db):
    return User.objects.create_user(
        email="hist-cap-scout-b@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
        is_active=True,
    )


@pytest.fixture
def admin(db):
    return User.objects.create_superuser(
        email="hist-cap-admin@example.com",
        password="StrongPass123!",
    )


@pytest.fixture
def brief(seeker):
    return ScoutBrief.objects.create(
        client=seeker,
        budget_min_ksh=10_000,
        budget_max_ksh=20_000,
        preferred_areas="Kilimani",
        current_stage=ScoutStage.BRIEF,
    )


def _post_message(api_client, user, brief, body: str) -> dict:
    _auth_as(api_client, user)
    url = reverse("brief-chat", kwargs={"brief_id": brief.id})
    r = api_client.post(url, {"body": body}, format="json")
    assert r.status_code == status.HTTP_201_CREATED, r.data
    return r.data


def _get_messages(api_client, user, brief) -> list:
    _auth_as(api_client, user)
    url = reverse("brief-chat", kwargs={"brief_id": brief.id})
    r = api_client.get(url)
    assert r.status_code == status.HTTP_200_OK, r.data
    return list(r.data)


@pytest.mark.django_db
class TestScoutHistoryCap:
    def test_scout_sees_only_post_assignment_messages(
        self, api_client, seeker, scout_a, scout_b, admin, brief
    ):
        """Scout B must not see messages that were sent while Scout A was assigned."""
        # Assign scout A and send a message.
        assign_scout(brief, scout=scout_a, assigned_by=admin)
        brief.refresh_from_db()
        m1 = _post_message(api_client, seeker, brief, "Hello from seeker (pre-reassign)")

        # Reassign to scout B.
        assign_scout(brief, scout=scout_b, assigned_by=admin)
        brief.refresh_from_db()

        # Send a message after reassignment.
        _post_message(api_client, seeker, brief, "Hello from seeker (post-reassign)")

        # Scout B should only see the post-reassignment message.
        messages = _get_messages(api_client, scout_b, brief)
        ids = [msg["id"] for msg in messages]
        assert m1["id"] not in ids, "Scout B must not see pre-reassignment messages"
        assert len(messages) == 1

    def test_client_sees_full_history(
        self, api_client, seeker, scout_a, scout_b, admin, brief
    ):
        """The client always sees the full message history."""
        assign_scout(brief, scout=scout_a, assigned_by=admin)
        brief.refresh_from_db()
        m1 = _post_message(api_client, seeker, brief, "Hello (pre-reassign)")

        assign_scout(brief, scout=scout_b, assigned_by=admin)
        brief.refresh_from_db()
        m2 = _post_message(api_client, seeker, brief, "Hello (post-reassign)")

        messages = _get_messages(api_client, seeker, brief)
        ids = [msg["id"] for msg in messages]
        assert m1["id"] in ids, "Client must see pre-reassignment messages"
        assert m2["id"] in ids, "Client must see post-reassignment messages"

    def test_first_assignment_no_regression(
        self, api_client, seeker, scout_a, admin, brief
    ):
        """First assignment: scout sees all messages (scout_assigned_at set before any
        messages in this test, so the cap does not apply)."""
        assign_scout(brief, scout=scout_a, assigned_by=admin)
        brief.refresh_from_db()
        # scout_assigned_at is set at assignment; messages after it are visible.
        m1 = _post_message(api_client, seeker, brief, "Message after first assignment")
        m2 = _post_message(api_client, seeker, brief, "Second message")

        messages = _get_messages(api_client, scout_a, brief)
        ids = [msg["id"] for msg in messages]
        assert m1["id"] in ids
        assert m2["id"] in ids

    def test_after_id_cursor_within_capped_window(
        self, api_client, seeker, scout_a, scout_b, admin, brief
    ):
        """after_id pagination still works within the scout's capped window."""
        assign_scout(brief, scout=scout_a, assigned_by=admin)
        brief.refresh_from_db()
        # Pre-reassignment message; scout B must not see it.
        _post_message(api_client, seeker, brief, "Pre-reassign message")

        assign_scout(brief, scout=scout_b, assigned_by=admin)
        brief.refresh_from_db()

        # Two post-reassignment messages.
        p1 = _post_message(api_client, seeker, brief, "Post-reassign message 1")
        p2 = _post_message(api_client, seeker, brief, "Post-reassign message 2")

        # Fetch with after cursor pointing to p1; expect only p2.
        _auth_as(api_client, scout_b)
        url = reverse("brief-chat", kwargs={"brief_id": brief.id})
        r = api_client.get(url, {"after": p1["id"]})
        assert r.status_code == status.HTTP_200_OK, r.data
        messages = list(r.data)
        ids = [msg["id"] for msg in messages]
        assert p1["id"] not in ids
        assert p2["id"] in ids
