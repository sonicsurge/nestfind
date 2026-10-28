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
    share_token = models.CharField(
        max_length=64, unique=True, null=True, blank=True, db_index=True
    )
    share_created_at = models.DateTimeField(null=True, blank=True)
    share_expires_at = models.DateTimeField(null=True, blank=True)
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
    return f"chat/{instance.thread.brief_id}/{filename}"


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
    lat = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    lng = models.DecimalField(
        max_digits=9, decimal_places=6, null=True, blank=True
    )
    location_label = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.kind} by {self.sender_id} @ {self.created_at}"
