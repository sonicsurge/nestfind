from django.contrib import admin, messages
from django.db.models import Count, Q

from apps.listings.models import (
    Listing,
    ListingDisclosureAccessEvent,
    ListingDisclosureGrant,
    ListingModerationEvent,
    ListingPhoto,
    ListingStatus,
    PropertyType,
    Report,
    ReportEnforcementEvent,
    ReportStatus,
)
from apps.listings.services import reject_listing


class ReadOnlyAdmin(admin.ModelAdmin):
    """Events and reports are reviewed in Django Admin, never mutated there."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ListingPhotoInline(admin.TabularInline):
    model = ListingPhoto
    extra = 0
    readonly_fields = (
        "id",
        "image",
        "quarantine_image",
        "normalized_image",
        "published_image",
        "sort_order",
        "uploaded_at",
    )
    can_delete = False

    def has_add_permission(self, request, obj=None):
        # Uploads must use the validated private-quarantine API path.
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(PropertyType)
class PropertyTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "status", "is_system", "created_by", "created_at")
    list_filter = ("status", "is_system")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("id", "normalized_name", "created_at")


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "poster",
        "status",
        "rent_ksh",
        "deposit_ksh",
        "advance_ksh",
        "property_type",
        "location_text",
        "viewing_scheduled_at",
        "published_at",
        "created_at",
        "open_report_count",
    )
    list_filter = ("status", "visibility", "is_furnished")

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.annotate(
            open_report_count=Count(
                "reports",
                filter=Q(reports__status=ReportStatus.OPEN),
            )
        )

    @admin.display(description="Open reports", ordering="open_report_count")
    def open_report_count(self, obj):
        return obj.open_report_count
    search_fields = ("title", "location_text", "poster__email", "caretaker_name")
    readonly_fields = (
        "id",
        "poster",
        "title",
        "description",
        "property_type",
        "rent_ksh",
        "deposit_ksh",
        "advance_ksh",
        "bedrooms",
        "is_furnished",
        "utilities",
        "location_text",
        "lat",
        "lng",
        "viewing_scheduled_at",
        "visibility",
        "university",
        "caretaker_name",
        "caretaker_phone",
        "status",
        "verification_badge",
        "student_eligible_override",
        "student_eligibility_reason",
        "student_eligibility_marked_by",
        "student_eligibility_marked_at",
        "published_at",
        "created_at",
        "updated_at",
    )
    fieldsets = (
        (
            None,
            {
                "fields": (
                    "id",
                    "poster",
                    "title",
                    "description",
                    "property_type",
                    "status",
                    "rejection_reason",
                    "verification_badge",
                )
            },
        ),
        (
            "Costs",
            {
                "fields": (
                    "rent_ksh",
                    "deposit_ksh",
                    "advance_ksh",
                )
            },
        ),
        (
            "Property",
            {
                "fields": (
                    "bedrooms",
                    "is_furnished",
                    "utilities",
                    "visibility",
                    "university",
                )
            },
        ),
        (
            "Student eligibility",
            {
                "fields": (
                    "student_eligible_override",
                    "student_eligibility_reason",
                    "student_eligibility_marked_by",
                    "student_eligibility_marked_at",
                )
            },
        ),
        (
            "Location",
            {
                "fields": (
                    "location_text",
                    "lat",
                    "lng",
                    "viewing_scheduled_at",
                )
            },
        ),
        (
            "Caretaker",
            {
                "fields": (
                    "caretaker_name",
                    "caretaker_phone",
                )
            },
        ),
        (
            "Timestamps",
            {
                "fields": (
                    "published_at",
                    "created_at",
                    "updated_at",
                )
            },
        ),
    )
    inlines = [ListingPhotoInline]
    # Approval requires the Next.js checklist/override API; keep Django Admin
    # as a constrained review fallback rather than a publication bypass.
    actions = ("reject_selected",)

    def has_add_permission(self, request):
        return False

    @admin.action(description="Reject selected (set rejection_reason first)")
    def reject_selected(self, request, queryset):
        pending = queryset.filter(status=ListingStatus.PENDING_REVIEW)
        rejected = 0
        skipped = 0
        for listing in pending:
            if not (listing.rejection_reason or "").strip():
                skipped += 1
                continue
            reject_listing(
                listing,
                reviewer=request.user,
                reason=listing.rejection_reason,
            )
            rejected += 1
        if rejected:
            self.message_user(
                request,
                f"Rejected {rejected} listing(s).",
                messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request,
                f"Skipped {skipped}: set rejection_reason before rejecting.",
                messages.ERROR,
            )


@admin.register(ListingPhoto)
class ListingPhotoAdmin(admin.ModelAdmin):
    list_display = ("id", "listing", "sort_order", "uploaded_at")
    readonly_fields = (
        "id",
        "listing",
        "image",
        "quarantine_image",
        "normalized_image",
        "published_image",
        "sort_order",
        "uploaded_at",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ListingDisclosureGrant)
class ListingDisclosureGrantAdmin(ReadOnlyAdmin):
    list_display = (
        "listing",
        "party",
        "seeker",
        "assigned_scout",
        "expires_at",
        "revoked_at",
    )
    readonly_fields = (
        "id",
        "party",
        "pair_id",
        "listing",
        "seeker",
        "assigned_scout",
        "issued_by",
        "scheduled_for",
        "issued_at",
        "expires_at",
        "revoked_at",
        "revoked_by",
        "revocation_reason",
    )


@admin.register(ListingDisclosureAccessEvent)
class ListingDisclosureAccessEventAdmin(ReadOnlyAdmin):
    list_display = ("listing", "actor", "grant", "decision", "created_at")
    readonly_fields = ("id", "listing", "actor", "grant", "decision", "created_at")


@admin.register(ListingModerationEvent)
class ListingModerationEventAdmin(ReadOnlyAdmin):
    list_display = ("listing", "reviewer", "action", "created_at")
    readonly_fields = (
        "id",
        "listing",
        "reviewer",
        "action",
        "checklist",
        "finding_categories",
        "finding_fields",
        "content_fingerprint",
        "override_reason",
        "created_at",
    )

@admin.register(Report)
class ReportAdmin(ReadOnlyAdmin):
    list_display = (
        "id",
        "listing",
        "reason",
        "status",
        "reporter",
        "created_at",
    )
    list_filter = ("status", "reason")
    search_fields = ("listing__title", "reporter__email", "details")
    readonly_fields = (
        "id", "listing", "reporter", "reason", "details", "status", "resolved_by", "created_at",
    )


@admin.register(ReportEnforcementEvent)
class ReportEnforcementEventAdmin(ReadOnlyAdmin):
    list_display = ("id", "report", "actor", "action", "created_at")
    search_fields = ("report__listing__title", "actor__email", "action")
    readonly_fields = ("id", "report", "actor", "action", "reason", "created_at")
