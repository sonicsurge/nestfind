"""Quota holds that stay visible until the model row accounts for the bytes."""

import uuid

from django.conf import settings
from django.db import models


class ReservationScope(models.TextChoices):
    VERIFICATION = "verification", "Verification"
    LISTING = "listing", "Listing"
    CHAT = "chat", "Chat"


class ByteReservation(models.Model):
    """Committed byte hold for one upload attempt.

    The row is created under the account or brief lock before blobs are written
    and removed after the model row stores those bytes. A crash leaves the row
    so later uploads still see the hold. `reconcile_byte_reservations` is the
    recovery path for rows older than the configured TTL.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    scope = models.CharField(max_length=16, choices=ReservationScope.choices)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="byte_reservations",
    )
    brief_id = models.UUIDField(null=True, blank=True)
    byte_count = models.PositiveBigIntegerField()
    storage_keys = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=["scope", "user"], name="core_bytere_scope_adbea6_idx"),
            models.Index(fields=["scope", "brief_id"], name="core_bytere_scope_23a7b4_idx"),
            models.Index(fields=["created_at"], name="core_bytere_created_735e02_idx"),
        ]
