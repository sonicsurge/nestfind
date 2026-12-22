"""PR-9.64 (NF-SEC-067): MPO chat images are stored as single-frame JPEG."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.tests.mpo_helpers import assert_single_frame_clean_jpeg, mpo_jpeg
from apps.scouts.models import ChatMessage, ScoutBrief, ScoutStage

PW = "MpoSynthetic!2026-pw"


def _login(user):
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": user.email, "password": PW}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


@pytest.mark.django_db
@pytest.mark.parametrize("orientation", [None, 6])
def test_NFSEC067_chat_mpo_accepted(orientation):
    seeker = User.objects.create_user(email="mpo.seeker@example.invalid", password=PW, role=Role.SEEKER)
    scout = User.objects.create_user(email="mpo.scout@example.invalid", password=PW, role=Role.SCOUT)
    staff = User.objects.create_superuser(email="mpo.staff@example.invalid", password=PW)
    brief = ScoutBrief.objects.create(
        client=seeker, budget_min_ksh=1, budget_max_ksh=2,
        preferred_areas="x", current_stage=ScoutStage.BRIEF,
    )
    r = _login(staff).post(
        reverse("admin-brief-assign-scout", args=[brief.id]), {"scout_id": str(scout.id)}, format="json"
    )
    assert r.status_code == 200, r.content
    r = _login(seeker).post(
        reverse("brief-chat", args=[brief.id]),
        {"kind": "image", "file": mpo_jpeg(orientation=orientation)},
        format="multipart",
    )
    assert r.status_code == 201, r.content
    msg = ChatMessage.objects.get(pk=r.data["id"])
    with msg.attachment.open("rb") as fh:
        data = fh.read()
    assert_single_frame_clean_jpeg(data, "chat")
