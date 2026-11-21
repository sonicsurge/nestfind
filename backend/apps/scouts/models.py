import uuid

from django.conf import settings
from django.db import models

from apps.verification.storage import private_media_storage


class ScoutStage(models.TextChoices):
    BRIEF = "brief", "Brief"
    SCOUTING = "scouting", "Scouting"
    VIEWINGS = "viewings", "Viewings"
    NEGOTIATION = "negotiation", "Negotiation"
    DOCUMENTATION = "documentation", "Documentation"
    COMPLETED = "completed", "Completed"


STAGE_ORDER = (
    ScoutStage.BRIEF,
    ScoutStage.SCOUTING,
    ScoutStage.VIEWINGS,
    ScoutStage.NEGOTIATION,
    ScoutStage.DOCUMENTATION,
    ScoutStage.COMPLETED,
)


class ScoutBrief(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="scout_briefs",
    )
    assigned_scout = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_briefs",
    )
    budget_min_ksh = models.PositiveIntegerField()
    budget_max_ksh = models.PositiveIntegerField()
    preferred_areas = models.TextField()
    must_haves = models.JSONField(default=dict, blank=True)
    move_in_date = models.DateField(null=True, blank=True)
    current_stage = models.CharField(
        max_length=20,
        choices=ScoutStage.choices,
        default=ScoutStage.BRIEF,
    )
    service_fee_quoted_ksh = models.PositiveIntegerField(null=True, blank=True)
    service_fee_paid = models.BooleanField(default=False)
    lease_confirmed = models.BooleanField(default=False)
    commission_amount_ksh = models.PositiveIntegerField(null=True, blank=True)
    commission_paid = models.BooleanField(default=False)
    share_token_prefix = models.CharField(max_length=16, blank=True, db_index=True)
    share_token_hash = models.CharField(max_length=128, blank=True)
    share_created_at = models.DateTimeField(null=True, blank=True)
    share_expires_at = models.DateTimeField(null=True, blank=True)
    guardian_safe_note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Brief {self.id} ({self.current_stage})"

    @property
    def payment_allowed(self) -> bool:
        try:
            return STAGE_ORDER.index(self.current_stage) >= STAGE_ORDER.index(
                ScoutStage.VIEWINGS
            )
        except ValueError:
            return False


class ScoutStageLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.ForeignKey(
        ScoutBrief,
        on_delete=models.CASCADE,
        related_name="stage_logs",
    )
    stage = models.CharField(max_length=20, choices=ScoutStage.choices)
    notes = models.TextField(blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="scout_stage_logs",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.brief_id} @ {self.stage}"


class ViewingStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class ViewingRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.ForeignKey(
        ScoutBrief, on_delete=models.CASCADE, related_name="viewings"
    )
    listing = models.ForeignKey(
        "listings.Listing", on_delete=models.PROTECT, null=True, blank=True
    )
    status = models.CharField(
        max_length=16, choices=ViewingStatus.choices, default=ViewingStatus.SCHEDULED
    )
    scheduled_for = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_viewings",
    )
    client_confirmed_at = models.DateTimeField(null=True, blank=True)
    client_confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_viewings",
    )
    evidence_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ScoutAuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.ForeignKey(
        ScoutBrief, on_delete=models.CASCADE, related_name="audit_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="scout_audit_events",
    )
    action = models.CharField(max_length=48)
    old_value = models.JSONField(default=dict)
    new_value = models.JSONField(default=dict)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Scout audit events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Scout audit events are immutable.")


class ChatThread(models.Model):
    """One private thread per assigned scout brief (ADR-009)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.OneToOneField(
        ScoutBrief,
        on_delete=models.CASCADE,
        related_name="chat_thread",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Chat for brief {self.brief_id}"


class ChatMessageKind(models.TextChoices):
    TEXT = "text", "Text"
    IMAGE = "image", "Image"
    FILE = "file", "File"
    LOCATION = "location", "Location"


class ChatQuoteSourceType(models.TextChoices):
    CHAT_MESSAGE = "chat_message", "Chat message"
    STAGE_LOG = "stage_log", "Stage update"


def chat_attachment_upload_to(instance: "ChatMessage", filename: str) -> str:
    # Random server path only — never embed brief/user UUIDs or original names (PR-9.23).
    ext = ""
    if filename and "." in filename:
        candidate = filename.rsplit(".", 1)[-1].lower()
        if candidate in {"jpg", "jpeg", "png", "webp", "pdf", "docx", "xlsx", "txt"}:
            ext = f".{candidate if candidate != 'jpeg' else 'jpg'}"
    return f"chat/{uuid.uuid4().hex}/{uuid.uuid4().hex}{ext}"


class ChatMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    thread = models.ForeignKey(
        ChatThread,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )
    kind = models.CharField(
        max_length=16,
        choices=ChatMessageKind.choices,
        default=ChatMessageKind.TEXT,
    )
    body = models.TextField(blank=True, default="")
    reply_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="replies",
    )
    quote_source_type = models.CharField(
        max_length=20,
        choices=ChatQuoteSourceType.choices,
        blank=True,
        default="",
    )
    quoted_stage_log = models.ForeignKey(
        ScoutStageLog,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="quoted_by_messages",
    )
    # Retained temporarily for a non-destructive migration. Never accept or render
    # these client-authored legacy fields; SEC-11 owns their retention/disposal.
    quote_body = models.TextField(blank=True, default="")
    quote_from = models.CharField(max_length=254, blank=True, default="")
    attachment = models.FileField(
        upload_to=chat_attachment_upload_to,
        storage=private_media_storage,
        blank=True,
        null=True,
    )
    lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    location_label = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.kind} by {self.sender_id} @ {self.created_at}"
