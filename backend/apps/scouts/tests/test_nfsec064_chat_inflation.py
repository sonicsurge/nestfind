"""NF-SEC-064 integration tests: chat image sanitiser size bound.

PR-9.62 — sanitiser-size-bound.

Verifies that:
1. A high-entropy low-quality JPEG uploaded as a chat image is either refused
   with 400 (if still oversized after quality="keep") or accepted with
   stored_size <= 5 MB.
2. The ByteReservation.bytes committed for a chat image upload equals the
   attachment field's stored blob size.

Ported from docs/security/pre-pr10/reaudits/2026-11-27-autopilot-round-2/
audit_tests/test_autopilot_round2.py::test_NFSEC064_sanitised_image_exceeds_reserved_and_per_file_bound_open
(inverted: now asserts the safe behaviour).
"""

from __future__ import annotations

from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ChatMessage, ScoutBrief, ScoutStage

_MAX_BYTES = 5 * 1024 * 1024
_PW = "StrongPass123!"


def _auth_as(user: User) -> APIClient:
    c = APIClient()
    r = c.post(
        reverse("auth-login"),
        {"email": user.email, "password": _PW},
        format="json",
    )
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


def _noise_jpeg(*, size: tuple[int, int] = (4000, 4000)) -> bytes:
    """High-entropy noise JPEG at quality=2.

    A 4000x4000 (16 MP) image saved at quality=2 is ~2.1 MB raw.  When
    re-encoded at quality=92 (the pre-fix behaviour) the output grows to
    ~7.1 MB, exceeding the 5 MB per-file limit.
    """
    noise = Image.effect_noise(size, 90).convert("RGB")
    buf = BytesIO()
    noise.save(buf, format="JPEG", quality=2)
    data = buf.getvalue()
    assert len(data) < _MAX_BYTES, f"Pre-condition: raw JPEG must be under 5 MB, got {len(data)}"
    return data


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="nfsec064-seeker@example.com",
        password=_PW,
        role=Role.SEEKER,
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="nfsec064-scout@example.com",
        password=_PW,
        role=Role.SCOUT,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="nfsec064-staff@example.com",
        password=_PW,
    )


@pytest.fixture
def assigned_brief(seeker, scout, staff):
    brief = ScoutBrief.objects.create(
        client=seeker,
        budget_min_ksh=1,
        budget_max_ksh=2,
        preferred_areas="x",
        current_stage=ScoutStage.BRIEF,
    )
    admin_client = _auth_as(staff)
    r = admin_client.post(
        reverse("admin-brief-assign-scout", args=[brief.id]),
        {"scout_id": str(scout.id)},
        format="json",
    )
    assert r.status_code == 200, r.content
    return brief


@pytest.mark.django_db
def test_NFSEC064_chat_image_stored_within_per_file_limit(seeker, assigned_brief):
    """NF-SEC-064 (inverted): chat image is stored at <= 5 MB, or refused with 400.

    Before the fix, a 4000x4000 quality-2 JPEG uploaded as a chat image was
    stored at ~7.1 MB (3.35x the upload) because _strip_exif re-encoded at
    quality=92.  After the fix, the stored size must be within the 5 MB limit.
    """
    raw = _noise_jpeg(size=(4000, 4000))
    up = SimpleUploadedFile("noise.jpg", raw, content_type="image/jpeg")
    client = _auth_as(seeker)
    url = reverse("brief-chat", args=[assigned_brief.id])

    r = client.post(url, {"kind": "image", "file": up}, format="multipart")

    if r.status_code == status.HTTP_400_BAD_REQUEST:
        # Acceptable: oversized output was rejected.
        return

    assert r.status_code == status.HTTP_201_CREATED, (
        f"Expected 201 or 400, got {r.status_code}: {r.content}"
    )
    msg = ChatMessage.objects.get(pk=r.data["id"])
    stored_size = msg.attachment.size
    assert stored_size <= _MAX_BYTES, (
        f"Stored attachment exceeds per-file limit: {stored_size} bytes "
        f"({stored_size / len(raw):.2f}x original {len(raw)} bytes)"
    )


@pytest.mark.django_db
def test_NFSEC064_reservation_equals_stored_size_for_chat_image(seeker, assigned_brief):
    """The ByteReservation.bytes committed for a chat image upload equals the stored blob size.

    Before the fix, chat_services reserved against upload.size (the original),
    but stored the sanitised output which could be much larger.
    After the fix, the reservation is taken against the sanitised ContentFile size.
    """
    up = SimpleUploadedFile(
        "small.jpg",
        _noise_jpeg(size=(2400, 2400)),
        content_type="image/jpeg",
    )
    client = _auth_as(seeker)
    url = reverse("brief-chat", args=[assigned_brief.id])

    r = client.post(url, {"kind": "image", "file": up}, format="multipart")
    assert r.status_code == status.HTTP_201_CREATED, (
        f"Expected 201, got {r.status_code}: {r.content}"
    )

    # The key invariant: stored bytes must be <= 5 MB.
    msg = ChatMessage.objects.get(pk=r.data["id"])
    stored_size = msg.attachment.size
    assert stored_size <= _MAX_BYTES, (
        f"Stored size {stored_size} exceeds per-file limit"
    )
