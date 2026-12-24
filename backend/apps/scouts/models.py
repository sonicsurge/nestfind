import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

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


class ViewingStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    ATTENDED = "attended", "Attended"
    COMPLETED = "completed", "Completed"
    CANCELLED = "cancelled", "Cancelled"


class GuardianUpdateCode(models.TextChoices):
    SEARCH_STARTED = "search_started", "Search started"
    HOMES_SHORTLISTED = "homes_shortlisted", "Homes shortlisted"
    VIEWING_SCHEDULED = "viewing_scheduled", "Viewing scheduled"
    VIEWING_COMPLETED = "viewing_completed", "Viewing completed"
    NEGOTIATION_IN_PROGRESS = "negotiation_in_progress", "Negotiation in progress"
    DOCUMENTATION_IN_PROGRESS = "documentation_in_progress", "Documentation in progress"
    SEARCH_COMPLETED = "search_completed", "Search completed"


# Fixed public copy only — never interpolate caller text (ADR-008 / PR-9.25).
GUARDIAN_UPDATE_COPY = {
    GuardianUpdateCode.SEARCH_STARTED: (
        "The Nestfind housing search has started."
    ),
    GuardianUpdateCode.HOMES_SHORTLISTED: (
        "Suitable homes have been shortlisted for review."
    ),
    GuardianUpdateCode.VIEWING_SCHEDULED: (
        "An accompanied viewing has been scheduled."
    ),
    GuardianUpdateCode.VIEWING_COMPLETED: (
        "An accompanied viewing has been completed."
    ),
    GuardianUpdateCode.NEGOTIATION_IN_PROGRESS: (
        "Negotiation on a shortlisted home is in progress."
    ),
    GuardianUpdateCode.DOCUMENTATION_IN_PROGRESS: (
        "Lease documentation is in progress."
    ),
    GuardianUpdateCode.SEARCH_COMPLETED: (
        "The Nestfind housing search is complete."
    ),
}


class ScoutBrief(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    client = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="scout_briefs",
    )
    # ADR-017: set when the client erased their account; the brief stays as the
    # finance/viewing evidence anchor with client-authored text redacted.
    client_tombstone_digest = models.CharField(max_length=64, blank=True, default="")
    assigned_scout = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_briefs",
    )
    # PR-9.60: timestamp set when assigned_scout is set; cleared on unassign.
    # list_messages caps the scout's view to messages on or after this date.
    scout_assigned_at = models.DateTimeField(null=True, blank=True)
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
    # Legacy free-text field retained empty after PR-9.25; public shares use codes.
    guardian_safe_note = models.TextField(blank=True, default="")
    guardian_update_code = models.CharField(
        max_length=40,
        choices=GuardianUpdateCode.choices,
        blank=True,
        default="",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # Commission amount only after lease; paid only with a positive amount.
            models.CheckConstraint(
                condition=Q(commission_amount_ksh__isnull=True)
                | Q(lease_confirmed=True),
                name="scout_brief_commission_requires_lease",
            ),
            models.CheckConstraint(
                condition=Q(commission_paid=False)
                | (
                    Q(commission_paid=True)
                    & Q(lease_confirmed=True)
                    & Q(commission_amount_ksh__isnull=False)
                    & Q(commission_amount_ksh__gt=0)
                ),
                name="scout_brief_commission_paid_requires_amount",
            ),
        ]

    def __str__(self) -> str:
        return f"Brief {self.id} ({self.current_stage})"

    @property
    def payment_allowed(self) -> bool:
        """Fee eligibility comes from a completed viewing, never stage name (ADR-016)."""
        return self.viewings.filter(status=ViewingStatus.COMPLETED).exists()


class ScoutStageLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.ForeignKey(
        ScoutBrief,
        on_delete=models.PROTECT,
        related_name="stage_logs",
    )
    stage = models.CharField(max_length=20, choices=ScoutStage.choices)
    # PR-9.46: explicit 2,000-character bound enforced at the serializer layer
    # (ADR-010 / PR-9.33) and mirrored as a database CHECK constraint added in
    # migration 0010_pr946_scout_stage_notes_bounds via RunSQL.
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


class ViewingRecord(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.ForeignKey(
        ScoutBrief, on_delete=models.PROTECT, related_name="viewings"
    )
    listing = models.ForeignKey(
        "listings.Listing", on_delete=models.PROTECT, null=True, blank=True
    )
    status = models.CharField(
        max_length=16, choices=ViewingStatus.choices, default=ViewingStatus.SCHEDULED
    )
    scheduled_for = models.DateTimeField(null=True, blank=True)
    attended_at = models.DateTimeField(null=True, blank=True)
    attended_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="attended_viewings",
    )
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
    staff_override_at = models.DateTimeField(null=True, blank=True)
    staff_override_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="override_completed_viewings",
    )
    staff_override_reason = models.TextField(blank=True, default="")
    evidence_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~Q(status=ViewingStatus.ATTENDED)
                | (
                    Q(attended_at__isnull=False)
                    & ~Q(evidence_note="")
                ),
                name="viewing_attended_requires_evidence",
            ),
            models.CheckConstraint(
                condition=~Q(status=ViewingStatus.COMPLETED)
                | (
                    Q(attended_at__isnull=False)
                    & (
                        Q(client_confirmed_at__isnull=False)
                        | ~Q(staff_override_reason="")
                    )
                ),
                name="viewing_completed_requires_confirm_or_override",
            ),
        ]


class ScoutAuditEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    brief = models.ForeignKey(
        ScoutBrief, on_delete=models.PROTECT, related_name="audit_events"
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
    location_label = models.CharField(max_length=120, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.kind} by {self.sender_id} @ {self.created_at}"
