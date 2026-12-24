import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from apps.verification.storage import private_media_storage


def listing_photo_upload_to(instance, filename):
    # Random names only; keep allowlisted prefix without original filenames (PR-9.23).
    return f"listings/{uuid.uuid4().hex}/{uuid.uuid4().hex}.upload"


def listing_photo_quarantine_upload_to(instance, filename):
    return f"listing-media/{uuid.uuid4().hex}/quarantine/{uuid.uuid4().hex}.upload"


def listing_photo_normalized_upload_to(instance, filename):
    return f"listing-media/{uuid.uuid4().hex}/normalized/{uuid.uuid4().hex}.jpg"


def listing_photo_published_upload_to(instance, filename):
    return f"listing-media/{uuid.uuid4().hex}/published/{uuid.uuid4().hex}.jpg"


def normalize_property_type_name(name: str) -> str:
    """Case-folded, whitespace-collapsed key used to deduplicate type names."""
    return " ".join((name or "").split()).casefold()


class PropertyTypeStatus(models.TextChoices):
    SYSTEM = "system", "System"
    APPROVED = "approved", "Approved"
    PENDING = "pending", "Pending review"
    REJECTED = "rejected", "Rejected"


PUBLIC_PROPERTY_TYPE_STATUSES = (
    PropertyTypeStatus.SYSTEM,
    PropertyTypeStatus.APPROVED,
)


class PropertyType(models.Model):
    # Custom names are public text: moderated like listing copy (PR-9.41, ADR-007).
    MAX_PENDING_PER_ACCOUNT = 3
    PUBLIC_LIST_CAP = 200

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    normalized_name = models.CharField(max_length=100, editable=False)
    slug = models.SlugField(max_length=120, unique=True)
    is_system = models.BooleanField(default=False)
    status = models.CharField(
        max_length=16,
        choices=PropertyTypeStatus.choices,
        default=PropertyTypeStatus.APPROVED,
        db_index=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="custom_property_types",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["normalized_name"], name="uniq_property_type_normalized_name"
            )
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
        self.name = " ".join((self.name or "").split())
        self.normalized_name = normalize_property_type_name(self.name)
        if self.is_system:
            self.status = PropertyTypeStatus.SYSTEM
        if not self.slug:
            base = slugify(self.name) or "property-type"
            slug = base
            n = 1
            while PropertyType.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                n += 1
                slug = f"{base}-{n}"
            self.slug = slug
        super().save(*args, **kwargs)


class ListingVisibility(models.TextChoices):
    GENERAL = "general", "General"
    STUDENT = "student", "Student"
    BOTH = "both", "Both"


class ListingStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_REVIEW = "pending_review", "Pending review"
    PUBLISHED = "published", "Published"
    REJECTED = "rejected", "Rejected"
    ARCHIVED = "archived", "Archived"


class VerificationBadge(models.TextChoices):
    NONE = "none", "None"
    VERIFIED_POSTER = "verified_poster", "Verified Poster"
    STUDENT_VERIFIED = "student_verified", "Student Verified"


class ModerationHoldSource(models.TextChoices):
    REPORT_TAKEDOWN = "report_takedown", "Report take-down"
    VERIFICATION_REVOKED = "verification_revoked", "Verification revoked"
    ELIGIBILITY_LOST = "eligibility_lost", "Student eligibility lost"
    TRUST_RECONCILIATION = "trust_reconciliation", "Trust reconciliation"


class Listing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    poster = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="listings",
    )
    # ADR-017: set when the poster erased their account; the row stays as a
    # non-public shell that reports, moderation events and viewings reference.
    poster_tombstone_digest = models.CharField(max_length=64, blank=True, default="")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    property_type = models.ForeignKey(
        PropertyType,
        on_delete=models.PROTECT,
        related_name="listings",
    )
    rent_ksh = models.PositiveIntegerField()
    deposit_ksh = models.PositiveIntegerField(null=True, blank=True)
    advance_ksh = models.PositiveIntegerField(null=True, blank=True)
    bedrooms = models.PositiveSmallIntegerField(default=0)
    is_furnished = models.BooleanField(default=False)
    utilities = models.JSONField(default=dict, blank=True)
    location_text = models.CharField(max_length=255)
    lat = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    lng = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    caretaker_name = models.CharField(max_length=120, blank=True, default="")
    caretaker_phone = models.CharField(max_length=32, blank=True, default="")
    viewing_scheduled_at = models.DateTimeField(null=True, blank=True)
    visibility = models.CharField(
        max_length=20,
        choices=ListingVisibility.choices,
        default=ListingVisibility.GENERAL,
    )
    university = models.ForeignKey(
        "universities.University",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="listings",
    )
    verification_badge = models.CharField(
        max_length=32,
        choices=VerificationBadge.choices,
        default=VerificationBadge.NONE,
    )
    # Admin mark for student browse when the poster is not Student Verified (Trust §4.3).
    student_eligible_override = models.BooleanField(default=False)
    student_eligibility_reason = models.TextField(blank=True, default="")
    student_eligibility_marked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="student_eligibility_marks",
    )
    student_eligibility_marked_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=ListingStatus.choices,
        default=ListingStatus.DRAFT,
    )
    rejection_reason = models.TextField(blank=True)
    # Pre-edit snapshot when withdrawing published/archived → draft (Cancel edit).
    edit_snapshot = models.JSONField(null=True, blank=True)
    # Moderation hold (PR-9.37, ADR-012/014): set by report take-down and
    # verification/eligibility quarantine; only staff paths clear it. Reason and
    # actor live in the immutable ListingModerationEvent, never on this row.
    moderation_hold_at = models.DateTimeField(null=True, blank=True)
    moderation_hold_source = models.CharField(
        max_length=32, choices=ModerationHoldSource.choices, blank=True, default=""
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def move_in_total(self) -> int:
        return (
            int(self.rent_ksh) + int(self.deposit_ksh or 0) + int(self.advance_ksh or 0)
        )

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class DisclosureAccessDecision(models.TextChoices):
    SERVED = "served", "Served"
    DENIED = "denied", "Denied"
    THROTTLED = "throttled", "Throttled"


class GrantParty(models.TextChoices):
    SEEKER = "seeker", "Seeker"
    SCOUT = "scout", "Scout"


class ListingDisclosureGrant(models.Model):
    """Staff-issued, revocable contact disclosure for ONE viewing party.

    PR-9.75: each staff action issues a pair of rows sharing ``pair_id``: one
    ``party=seeker`` and one ``party=scout``. ``seeker`` and ``assigned_scout``
    are the viewing context on both rows; the holder is ``seeker`` for the
    seeker row and ``assigned_scout`` for the scout row. Rows expire and are
    revoked independently.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, related_name="disclosure_grants"
    )
    seeker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="listing_disclosure_grants",
    )
    assigned_scout = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_listing_disclosure_grants",
    )
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="issued_listing_disclosure_grants",
    )
    scheduled_for = models.DateTimeField()
    issued_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="revoked_listing_disclosure_grants",
    )
    revocation_reason = models.TextField(blank=True)
    party = models.CharField(
        max_length=8, choices=GrantParty.choices, default=GrantParty.SEEKER
    )
    pair_id = models.UUIDField(default=uuid.uuid4, db_index=True)

    class Meta:
        ordering = ["-issued_at"]
        indexes = [
            models.Index(
                fields=["listing", "party", "seeker", "expires_at"],
                name="listings_ld_grant_seeker_idx",
            ),
            models.Index(
                fields=["listing", "party", "assigned_scout", "expires_at"],
                name="listings_ld_grant_scout_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(party__in=["seeker", "scout"]),
                name="listings_ld_grant_party_valid",
            ),
        ]

    @property
    def is_active(self) -> bool:
        from django.utils import timezone

        return self.revoked_at is None and self.expires_at > timezone.now()


class ListingDisclosureAccessEvent(models.Model):
    """Non-PII audit event for every contact decision."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing, on_delete=models.CASCADE, related_name="disclosure_access_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="listing_disclosure_access_events",
    )
    grant = models.ForeignKey(
        ListingDisclosureGrant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="access_events",
    )
    decision = models.CharField(max_length=16, choices=DisclosureAccessDecision.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ListingModerationAction(models.TextChoices):
    APPROVED = "approved", "Approved"
    APPROVED_OVERRIDE = "approved_override", "Approved with override"
    REJECTED = "rejected", "Rejected"
    VERIFICATION_REVOKED = "verification_revoked", "Verification revoked"
    STUDENT_ELIGIBILITY_LOST = "student_eligibility_lost", "Student eligibility lost"
    HOLD_SET = "hold_set", "Moderation hold set"
    HOLD_CLEARED = "hold_cleared", "Moderation hold cleared"


class ListingModerationEvent(models.Model):
    """Append-only moderation result without retaining matched public text."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing, on_delete=models.PROTECT, related_name="moderation_events"
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="listing_moderation_events",
    )
    action = models.CharField(max_length=32, choices=ListingModerationAction.choices)
    checklist = models.JSONField(default=dict)
    finding_categories = models.JSONField(default=list)
    finding_fields = models.JSONField(default=list)
    content_fingerprint = models.CharField(max_length=64)
    override_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Listing moderation events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Listing moderation events are immutable.")


class ListingPhoto(models.Model):
    MAX_PHOTOS = 10

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    # Kept temporarily as an unserved legacy source for the explicit migration
    # command. New rows never write it; PR-9.11 owns later disposal.
    image = models.ImageField(upload_to=listing_photo_upload_to, blank=True)
    quarantine_image = models.FileField(
        upload_to=listing_photo_quarantine_upload_to,
        storage=private_media_storage,
        blank=True,
    )
    normalized_image = models.ImageField(
        upload_to=listing_photo_normalized_upload_to,
        storage=private_media_storage,
        blank=True,
    )
    published_image = models.ImageField(
        upload_to=listing_photo_published_upload_to,
        storage=private_media_storage,
        blank=True,
    )
    sort_order = models.PositiveSmallIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "uploaded_at"]

    def __str__(self) -> str:
        return f"Photo {self.sort_order} for {self.listing_id}"


class ReportReason(models.TextChoices):
    PAY_BEFORE_VIEWING = "pay_before_viewing", "Pay before viewing"
    FAKE_LISTING = "fake_listing", "Fake listing"
    OTHER = "other", "Other"


class ReportStatus(models.TextChoices):
    OPEN = "open", "Open"
    WARNED = "warned", "Warned"
    TAKEN_DOWN = "taken_down", "Taken down"
    DISMISSED = "dismissed", "Dismissed"
    RESTORED = "restored", "Restored"


class Report(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing,
        on_delete=models.PROTECT,
        related_name="reports",
    )
    # ADR-017: a reporter's erasure detaches them but keeps the report.
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="listing_reports",
    )
    reporter_tombstone_digest = models.CharField(max_length=64, blank=True, default="")
    reason = models.CharField(max_length=32, choices=ReportReason.choices)
    details = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=ReportStatus.choices,
        default=ReportStatus.OPEN,
    )
    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_listing_reports",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Report {self.reason} on {self.listing_id} ({self.status})"


class ReportEnforcementEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report = models.ForeignKey(
        Report, on_delete=models.PROTECT, related_name="enforcement_events"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="report_enforcement_events",
    )
    action = models.CharField(max_length=24)
    reason = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Report enforcement events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Report enforcement events are immutable.")
