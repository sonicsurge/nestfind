import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify


def listing_photo_upload_to(instance, filename):
    return f"listings/{instance.listing_id}/{uuid.uuid4().hex}_{filename}"


class PropertyType(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120, unique=True)
    is_system = models.BooleanField(default=False)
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

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs):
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


class Listing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    poster = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="listings",
    )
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
    status = models.CharField(
        max_length=20,
        choices=ListingStatus.choices,
        default=ListingStatus.DRAFT,
    )
    rejection_reason = models.TextField(blank=True)
    # Pre-edit snapshot when withdrawing published/archived → draft (Cancel edit).
    edit_snapshot = models.JSONField(null=True, blank=True, default=None)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def move_in_total(self) -> int:
        return (
            int(self.rent_ksh)
            + int(self.deposit_ksh or 0)
            + int(self.advance_ksh or 0)
        )

    def __str__(self) -> str:
        return f"{self.title} ({self.status})"


class ListingPhoto(models.Model):
    MAX_PHOTOS = 10

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="photos",
    )
    image = models.ImageField(upload_to=listing_photo_upload_to)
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
    RESOLVED = "resolved", "Resolved"
    DISMISSED = "dismissed", "Dismissed"


class Report(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    listing = models.ForeignKey(
        Listing,
        on_delete=models.CASCADE,
        related_name="reports",
    )
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="listing_reports",
    )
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
