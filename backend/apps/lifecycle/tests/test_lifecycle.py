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
from apps.core.media import MediaValidationError
from apps.core.quotas import assert_verification_quota
from apps.lifecycle.models import (
    BlobDeletionEvent,
    BlobDeletionTask,
    DeletionState,
    ErasureTombstone,
    LegalHold,
    MediaOrphanInventory,
)
from apps.lifecycle.services import (
    alert_and_redact_dead_letters,
    attempt_blob_deletion,
    expire_orphan_inventories,
    object_key_digest,
    queue_blob_deletion,
)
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
    # Successful deletion clears the mutable work item; durable events keep digests only.
    assert not BlobDeletionTask.objects.filter(object_key=key).exists()
    assert not private_media_storage.exists(key)
    deleted = BlobDeletionEvent.objects.filter(outcome="deleted")
    assert deleted.exists()
    assert all(event.object_key_digest for event in deleted)
    assert not any(
        hasattr(event, "object_key") and getattr(event, "object_key", None) == key
        for event in deleted
    )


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


@pytest.mark.django_db(transaction=True)
def test_dead_letter_events_use_digest_and_alert_then_redact(monkeypatch):
    from django.core.files.base import ContentFile

    key = "verification/dead/letter.png"
    private_media_storage.save(key, ContentFile(b"synthetic"))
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
    event = BlobDeletionEvent.objects.filter(task=task, outcome="dead_letter").latest(
        "created_at"
    )
    assert event.object_key_digest == object_key_digest("private", key)
    assert "object_key" not in {f.name for f in BlobDeletionEvent._meta.fields}

    BlobDeletionTask.objects.filter(pk=task.pk).update(
        created_at=timezone.now() - timedelta(days=31)
    )
    monkeypatch.setattr(private_media_storage, "exists", lambda name: True)
    stats = alert_and_redact_dead_letters()
    assert stats["alerted"] == 1
    assert stats["redacted"] == 0
    task.refresh_from_db()
    assert task.alerted_at is not None
    assert task.object_key == key

    # Object absent => resolution redacts identifying fields.
    monkeypatch.setattr(private_media_storage, "exists", lambda name: False)
    stats = alert_and_redact_dead_letters()
    assert stats["redacted"] == 1
    task.refresh_from_db()
    assert task.state == DeletionState.REDACTED
    assert task.object_key == ""
    assert task.owner_id == ""


@pytest.mark.django_db
def test_orphan_inventory_expiry_windows():
    applied = MediaOrphanInventory.objects.create(
        minimum_age_seconds=3600,
        candidates=[{"storage_alias": "private", "object_key": "verification/a/b.png"}],
        candidate_count=1,
        applied_at=timezone.now() - timedelta(days=8),
    )
    unresolved = MediaOrphanInventory.objects.create(
        minimum_age_seconds=3600,
        candidates=[],
        candidate_count=0,
        created_at=timezone.now() - timedelta(days=31),
    )
    # created_at is auto_now_add; force older timestamp.
    MediaOrphanInventory.objects.filter(pk=unresolved.pk).update(
        created_at=timezone.now() - timedelta(days=31)
    )
    MediaOrphanInventory.objects.filter(pk=applied.pk).update(
        applied_at=timezone.now() - timedelta(days=8)
    )
    assert expire_orphan_inventories() >= 2
    assert not MediaOrphanInventory.objects.filter(
        pk__in=[applied.pk, unresolved.pk]
    ).exists()


@pytest.mark.django_db
def test_verification_quota_blocks_oversized_account(user, settings):
    settings.NESTFIND_QUOTA_VERIFICATION_BYTES = 100
    _application(user)
    with pytest.raises(MediaValidationError, match="quota"):
        assert_verification_quota(user, additional_bytes=50)


@pytest.mark.django_db(transaction=True)
def test_run_data_lifecycle_is_idempotent_for_91_day_old_application(user):
    """PR-9.43: the timed job may re-run; a second run changes nothing."""
    from django.core.management import call_command

    application = _application(user, status=VerificationStatus.APPROVED)
    application.reviewed_at = timezone.now() - timedelta(days=91)
    application.save(update_fields=["reviewed_at"])
    key = application.id_front.name
    call_command("run_data_lifecycle", limit=10)
    application.refresh_from_db()
    assert not application.id_front
    assert not private_media_storage.exists(key)
    events = BlobDeletionEvent.objects.count()
    call_command("run_data_lifecycle", limit=10)
    assert BlobDeletionEvent.objects.count() == events
    assert not BlobDeletionTask.objects.filter(state=DeletionState.DEAD_LETTER).exists()
