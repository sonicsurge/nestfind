"""People see error texts that were written for them, and no others."""

import ast
from pathlib import Path

import pytest
from django.apps import apps
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief, ScoutStage

INTERNAL = "invalid literal for int(): /srv/nestfind/private"


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker@example.com", password="Password123!", role=Role.SEEKER
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="scout@example.com", password="Password123!", role=Role.SCOUT
    )


@pytest.fixture
def brief(seeker, scout):
    return ScoutBrief.objects.create(
        client=seeker,
        assigned_scout=scout,
        budget_min_ksh=10000,
        budget_max_ksh=20000,
        preferred_areas="Westlands",
        current_stage=ScoutStage.SCOUTING,
    )


def as_user(user, **options) -> APIClient:
    client = APIClient(**options)
    client.force_authenticate(user)
    return client


def test_a_refused_rule_tells_the_user_why(scout, brief):
    answer = as_user(scout).patch(
        reverse("scout-brief-stage", args=[brief.id]),
        {"stage": ScoutStage.BRIEF, "notes": "Back to the start"},
        format="json",
    )
    assert answer.status_code == 400
    assert answer.json() == {"detail": "Cannot move a brief backward."}


def test_an_unexpected_error_keeps_its_text_to_itself(scout, brief, monkeypatch):
    def broken(*args, **kwargs):
        raise ValueError(INTERNAL)

    monkeypatch.setattr("apps.scouts.views.update_brief_stage", broken)
    answer = as_user(scout, raise_request_exception=False).patch(
        reverse("scout-brief-stage", args=[brief.id]),
        {"stage": ScoutStage.VIEWINGS, "notes": "A note"},
        format="json",
    )
    assert answer.status_code == 500
    assert INTERNAL not in answer.content.decode()


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ({"body": "   "}, "Message body is required."),
        (
            {"body": "Hi", "quote_source_type": "chat_message"},
            "quote_source_type and quote_source_id are required together.",
        ),
        (
            {
                "body": "Hi",
                "quote_source_type": "stage_log",
                "quote_source_id": "00000000-0000-4000-8000-000000000000",
            },
            "quote source is not accessible in this brief.",
        ),
    ],
)
def test_chat_errors_are_plain_sentences(seeker, brief, message, expected):
    answer = as_user(seeker).post(
        reverse("brief-chat", args=[brief.id]), message, format="json"
    )
    assert answer.status_code == 400
    assert answer.json() == {"detail": expected}


def test_a_refused_chat_file_is_explained_in_plain_words(seeker, brief):
    not_a_picture = SimpleUploadedFile("room.png", b"just text", content_type="image/png")
    answer = as_user(seeker).post(
        reverse("brief-chat", args=[brief.id]),
        {"kind": "image", "file": not_a_picture},
        format="multipart",
    )
    assert answer.status_code == 400
    assert answer.json() == {
        "detail": "Image signature does not match declared media type."
    }


GENERAL = {"Exception", "ValueError", "TypeError", "KeyError", "OSError", "ValidationError"}


def _shown_general_errors(path: Path) -> list[str]:
    """Find `except ValueError as exc` blocks that turn the error into text."""
    found = []
    for node in ast.walk(ast.parse(path.read_text())):
        if not (isinstance(node, ast.ExceptHandler) and node.name and node.type):
            continue
        caught = {n.id for n in ast.walk(node.type) if isinstance(n, ast.Name)}
        shown = any(
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id in {"str", "repr"}
            and any(isinstance(a, ast.Name) and a.id == node.name for a in n.args)
            for part in node.body
            for n in ast.walk(part)
        )
        if caught & GENERAL and shown:
            found.append(f"{path.name}:{node.lineno}")
    return found


def test_no_api_code_shows_the_text_of_a_general_error():
    files = [
        path
        for app in apps.get_app_configs()
        if app.name.startswith("apps.")
        for path in Path(app.path).glob("*.py")
        if path.stem.endswith(("views", "serializers", "services"))
    ]
    assert len(files) > 15
    assert [line for path in files for line in _shown_general_errors(path)] == []
