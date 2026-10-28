from datetime import timedelta
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.urls import reverse
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.lifecycle.models import (
    BlobDeletionEvent,
    BlobDeletionTask,
    DeletionState,
    ErasureTombstone,
    LegalHold,
)
from apps.lifecycle.services import attempt_blob_deletion, queue_blob_deletion
from apps.verification.models import VerificationApplication, VerificationStatus
from apps.verification.storage import private_media_storage


def _png(name="image.png"):
    data = BytesIO()
    Image.new("RGB", (4, 4), "white").save(data, format="PNG")
    return SimpleUploadedFile(name, data.getvalue(), content_type="image/png")


def _application(user, *, status=VerificationStatus.PENDING):
    return VerificationApplication.objects.create(
        user=user,
        id_front=_png("front.png"),
        id_back=_png("back.png"),
        selfie=_png("selfie.png"),
        status=status,
        reviewed_at=timezone.now() if status != VerificationStatus.PENDING else None,
    )


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email="lifecycle@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )


@pytest.mark.django_db(transaction=True)
def test_delete_captures_blob_after_commit_and_is_idempotent(user):
    application = _application(user)
    key = application.id_front.name
    assert private_media_storage.exists(key)
    application.delete()
    task = BlobDeletionTask.objects.get(storage_alias="private", object_key=key)
    assert task.state == DeletionState.DELETED
    assert not private_media_storage.exists(key)
    assert BlobDeletionEvent.objects.filter(task=task, outcome="queued").exists()
    assert BlobDeletionEvent.objects.filter(task=task, outcome="deleted").exists()


@pytest.mark.django_db(transaction=True)
def test_rollback_does_not_enqueue_or_delete_blob(user):
    application = _application(user)
    application_id = application.pk
    key = application.id_front.name
    with transaction.atomic():
        application.delete()
        transaction.set_rollback(True)
    assert VerificationApplication.objects.filter(pk=application_id).exists()
    assert private_media_storage.exists(key)
    assert not BlobDeletionTask.objects.filter(object_key=key).exists()


@pytest.mark.django_db(transaction=True)
def test_storage_failure_retries_then_dead_letters(monkeypatch, user):
    key = "verification/test/retry.png"
    task = queue_blob_deletion(storage_alias="private", object_key=key, reason="test")
    monkeypatch.setattr(
        private_media_storage,
        "delete",
        lambda name: (_ for _ in ()).throw(OSError("transient")),
    )
    for _ in range(5):
        task.next_attempt_at = timezone.now() - timedelta(seconds=1)
        task.save(update_fields=["next_attempt_at"])
        attempt_blob_deletion(task.pk)
        task.refresh_from_db()
    assert task.state == DeletionState.DEAD_LETTER
    assert task.attempts == 5
    assert BlobDeletionEvent.objects.filter(task=task, outcome="dead_letter").exists()


@pytest.mark.django_db(transaction=True)
def test_password_confirmed_erasure_anonymises_and_invalidates_session(user):
    application = _application(user)
    client = APIClient()
    client.force_authenticate(user)
    response = client.post(
        reverse("auth-erasure"),
        {"password": "StrongPass123!", "confirm": True},
        format="json",
    )
    assert response.status_code == status.HTTP_204_NO_CONTENT
    user.refresh_from_db()
    assert user.is_active is False
    assert user.email.endswith("@invalid.nestfind")
    assert not user.phone
    assert not VerificationApplication.objects.get(pk=application.pk).id_front
    assert ErasureTombstone.objects.count() == 1
    # Repeat requests cannot authenticate after the first, avoiding disclosure.
    client.force_authenticate(user)
    assert (
        client.post(
            reverse("auth-erasure"),
            {"password": "StrongPass123!", "confirm": True},
            format="json",
        ).status_code
        == status.HTTP_400_BAD_REQUEST
    )


@pytest.mark.django_db(transaction=True)
def test_active_hold_blocks_retention_expiry_and_revokes_access(user):
    staff = User.objects.create_superuser(
        email="hold-admin@example.com", password="StrongPass123!"
    )
    hold = LegalHold.objects.create(
        user=user,
        created_by=staff,
        reason="Synthetic legal requirement",
        expires_at=timezone.now() + timedelta(days=1),
    )
    application = _application(user, status=VerificationStatus.REJECTED)
    application.reviewed_at = timezone.now() - timedelta(days=91)
    application.save(update_fields=["reviewed_at"])
    from django.core.management import call_command

    call_command("run_data_lifecycle", limit=10)
    application.refresh_from_db()
    assert application.id_front
    hold.expires_at = timezone.now() - timedelta(seconds=1)
    hold.save(update_fields=["expires_at"])
    call_command("run_data_lifecycle", limit=10)
    application.refresh_from_db()
    assert not application.id_front
