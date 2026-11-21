import uuid

from django.conf import settings
from django.db import models


class DeletionState(models.TextChoices):
    PENDING = "pending", "Pending"
    DELETED = "deleted", "Deleted"
    DEAD_LETTER = "dead_letter", "Dead letter"
    REDACTED = "redacted", "Redacted"


class BlobDeletionTask(models.Model):
    """Mutable work item; full object_key only while actively pending/dead-letter."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    storage_alias = models.CharField(max_length=24)
    object_key = models.CharField(max_length=1024, blank=True, default="")
    owner_kind = models.CharField(max_length=80, blank=True)
    owner_id = models.CharField(max_length=64, blank=True)
    reason = models.CharField(max_length=80)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_attempt_at = models.DateTimeField()
    state = models.CharField(
        max_length=16, choices=DeletionState.choices, default=DeletionState.PENDING
    )
    last_error = models.CharField(max_length=500, blank=True)
    alerted_at = models.DateTimeField(null=True, blank=True)
    redacted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["storage_alias", "object_key"],
                condition=~models.Q(object_key=""),
                name="unique_blob_deletion_key",
            )
        ]
        indexes = [models.Index(fields=["state", "next_attempt_at"])]


class BlobDeletionEvent(models.Model):
    """Append-only operational evidence with HMAC digests only (no full keys)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    task = models.ForeignKey(
        BlobDeletionTask,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )
    storage_alias = models.CharField(max_length=24)
    object_key_digest = models.CharField(max_length=64)
    attempt = models.PositiveSmallIntegerField(default=0)
    outcome = models.CharField(max_length=24)
    detail = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Blob deletion events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError(
            "Blob deletion events may only be expired by the lifecycle job."
        )


class AccountErasureRequest(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="erasure_requests",
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    outcome = models.CharField(max_length=24, default="completed")

    class Meta:
        ordering = ["-requested_at"]


class ErasureTombstone(models.Model):
    """Redacted durable completion record, keyed only by a keyed subject digest."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    subject_digest = models.CharField(max_length=64, unique=True)
    erasure_request = models.OneToOneField(
        AccountErasureRequest, on_delete=models.PROTECT, related_name="tombstone"
    )
    completed_at = models.DateTimeField()
    schema_version = models.PositiveSmallIntegerField(default=1)


class LegalHold(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="legal_holds"
    )
    reason = models.TextField()
    expires_at = models.DateTimeField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_legal_holds",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    renewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "expires_at"])]


class MediaOrphanInventory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    minimum_age_seconds = models.PositiveIntegerField()
    candidates = models.JSONField(default=list)
    candidate_count = models.PositiveIntegerField(default=0)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    applied_at = models.DateTimeField(null=True, blank=True)


class RestoreGate(models.Model):
    """A completed row permits media only while restore mode is enabled."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    restore_run_id = models.CharField(max_length=80, unique=True)
    ledger_digest = models.CharField(max_length=64)
    reconciled_at = models.DateTimeField(auto_now_add=True)
