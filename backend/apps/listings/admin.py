from django.contrib import admin, messages

from apps.listings.models import (
    Listing,
    ListingPhoto,
    ListingStatus,
    PropertyType,
    Report,
)
from apps.listings.services import approve_listing, reject_listing


class ListingPhotoInline(admin.TabularInline):
    model = ListingPhoto
    extra = 0
    readonly_fields = ("id", "uploaded_at")


@admin.register(PropertyType)
class PropertyTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_system", "created_by", "created_at")
    list_filter = ("is_system",)
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("id", "created_at")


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
    )
    list_filter = ("status", "visibility", "is_furnished")
    search_fields = ("title", "location_text", "poster__email", "caretaker_name")
    readonly_fields = (
        "id",
        "verification_badge",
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
    actions = ("approve_selected", "reject_selected")

    @admin.action(description="Approve selected pending listings")
    def approve_selected(self, request, queryset):
        pending = queryset.filter(status=ListingStatus.PENDING_REVIEW)
        count = 0
        for listing in pending:
            approve_listing(listing, reviewer=request.user)
            count += 1
        self.message_user(
            request,
            f"Approved {count} listing(s).",
            messages.SUCCESS if count else messages.WARNING,
        )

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
    readonly_fields = ("id", "uploaded_at")


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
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
    readonly_fields = ("id", "created_at")
    raw_id_fields = ("listing", "reporter", "resolved_by")
