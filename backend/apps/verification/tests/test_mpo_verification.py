"""PR-9.64 (NF-SEC-067): MPO verification IDs are stored as single-frame JPEG."""

import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.tests.mpo_helpers import assert_single_frame_clean_jpeg, mpo_jpeg, png
from apps.verification.models import VerificationApplication

PW = "MpoSynthetic!2026-pw"


@pytest.mark.django_db
def test_NFSEC067_verification_mpo_accepted():
    user = User.objects.create_user(
        email="mpo.poster@example.invalid", password=PW, role=Role.POSTER, poster_type="landlord"
    )
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": user.email, "password": PW}, format="json")
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    r = c.post(
        reverse("verification-apply"),
        {"id_front": mpo_jpeg("f.jpg"), "id_back": png("b.png"), "selfie": png("s.png")},
        format="multipart",
    )
    assert r.status_code == 201, r.content
    app = VerificationApplication.objects.get(pk=r.data["id"])
    with app.id_front.open("rb") as fh:
        data = fh.read()
    assert_single_frame_clean_jpeg(data, "id_front")
