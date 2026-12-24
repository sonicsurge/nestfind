import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.verification.storage import private_media_storage


def verification_upload_to(instance, filename):
    # Random server path only — never embed user UUIDs or original filenames (ADR-011).
    ext = ""
    if filename and "." in filename:
        candidate = filename.rsplit(".", 1)[-1].lower()
        if candidate in {"jpg", "jpeg", "png", "pdf"}:
            ext = f".{candidate if candidate != 'jpeg' else 'jpg'}"
    return f"verification/{uuid.uuid4().hex}/{uuid.uuid4().hex}{ext}"


class VerificationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    REVOKED = "revoked", "Revoked"


class VerificationDecisionAction(models.TextChoices):
    APPROVED = "approved", "Approved"
    REJECTED = "rejected", "Rejected"
    REVOKED = "revoked", "Revoked"


class VerificationAssuranceLevel(models.TextChoices):
    MANUAL_SUBMITTED_PHOTO = "manual_submitted_photo", "Manual submitted-photo comparison"


MANUAL_REVIEW_ATTESTATION_KEYS = (
    "id_front_reviewed",
    "id_back_reviewed",
    "submitted_photo_compared",
    "identity_consistent",
)


class VaultAccessDecision(models.TextChoices):
    SERVED = "served", "Served"
    DENIED = "denied", "Denied"
    FAILED = "failed", "Failed"


class VerificationApplication(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="verification_applications",
    )
    id_front = models.FileField(
        upload_to=verification_upload_to,
        storage=private_media_storage,
    )
    id_back = models.FileField(
        upload_to=verification_upload_to,
        storage=private_media_storage,
    )
    selfie = models.FileField(
        upload_to=verification_upload_to,
        storage=private_media_storage,
    )
    approval_letter = models.FileField(
        upload_to=verification_upload_to,
        storage=private_media_storage,
        blank=True,
        null=True,
    )
    status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_verifications",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    assurance_level = models.CharField(
        max_length=40,
        choices=VerificationAssuranceLevel.choices,
        default=VerificationAssuranceLevel.MANUAL_SUBMITTED_PHOTO,
    )
    reviewer_attestation = models.JSONField(default=dict, blank=True)
    attested_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user"],
                condition=Q(status=VerificationStatus.PENDING),
                name="one_pending_verification_per_user",
            )
        ]

    def __str__(self) -> str:
        return f"{self.user_id} ({self.status})"

    @property
    def has_approval_letter(self) -> bool:
        return bool(self.approval_letter)


class VerificationDecisionEvent(models.Model):
    """Append-only evidence of a terminal verification decision."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        VerificationApplication,
        on_delete=models.PROTECT,
        related_name="decision_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="verification_decision_events",
    )
    action = models.CharField(max_length=16, choices=VerificationDecisionAction.choices)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Verification decision events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Verification decision events are immutable.")


class VerificationVaultAccessEvent(models.Model):
    """Append-only, metadata-only evidence of private verification-file access."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    application = models.ForeignKey(
        VerificationApplication, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="vault_access_events",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="verification_vault_access_events",
    )
    field = models.CharField(max_length=32)
    decision = models.CharField(max_length=16, choices=VaultAccessDecision.choices)
    request_id = models.UUIDField(default=uuid.uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["application", "created_at"])]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Verification vault access events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Verification vault access events are immutable.")
