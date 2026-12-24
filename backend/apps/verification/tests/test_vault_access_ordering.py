"""Vault SERVED is recorded only after storage open succeeds (ADR-011)."""

from __future__ import annotations

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.verification.models import (
    VaultAccessDecision,
    VerificationApplication,
    VerificationVaultAccessEvent,
)


def _png(name="selfie.png"):
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), "white").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="vault-staff@example.com", password="StrongPass123!"
    )


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="vault-poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )


@pytest.fixture
def pending_app(poster):
    return VerificationApplication.objects.create(
        user=poster,
        id_front=_png("front.png"),
        id_back=_png("back.png"),
        selfie=_png("selfie.png"),
    )


@pytest.mark.django_db
def test_vault_served_after_open(staff, pending_app):
    client = APIClient()
    client.force_authenticate(staff)
    response = client.get(
        reverse(
            "admin-verification-file",
            kwargs={"application_id": pending_app.id, "field": "selfie"},
        )
    )
    assert response.status_code == status.HTTP_200_OK
    event = VerificationVaultAccessEvent.objects.get(
        application=pending_app, field="selfie"
    )
    assert event.decision == VaultAccessDecision.SERVED


@pytest.mark.django_db
def test_vault_failed_when_open_raises(monkeypatch, staff, pending_app):
    client = APIClient()
    client.force_authenticate(staff)

    def _boom(*args, **kwargs):
        raise OSError("storage unavailable")

    monkeypatch.setattr(
        "apps.verification.admin_views.open_private_file", _boom
    )
    response = client.get(
        reverse(
            "admin-verification-file",
            kwargs={"application_id": pending_app.id, "field": "selfie"},
        )
    )
    assert response.status_code == status.HTTP_404_NOT_FOUND
    event = VerificationVaultAccessEvent.objects.get(
        application=pending_app, field="selfie"
    )
    assert event.decision == VaultAccessDecision.FAILED
    assert not VerificationVaultAccessEvent.objects.filter(
        application=pending_app, decision=VaultAccessDecision.SERVED
    ).exists()


@pytest.mark.django_db
def test_verification_paths_exclude_user_uuid_and_original_name(pending_app, poster):
    path = pending_app.id_front.name
    assert str(poster.id) not in path
    assert "front.png" not in path
    assert path.startswith("verification/")
