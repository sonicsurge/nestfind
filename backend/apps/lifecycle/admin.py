from django.contrib import admin, messages
from django.utils import timezone

from .models import (
    AccountErasureRequest,
    BlobDeletionEvent,
    BlobDeletionTask,
    ErasureTombstone,
    LegalHold,
    MediaOrphanInventory,
    RestoreGate,
)


@admin.register(LegalHold)
class LegalHoldAdmin(admin.ModelAdmin):
    list_display = ("user", "expires_at", "created_by", "created_at", "renewed_at")
    list_filter = ("expires_at",)
    search_fields = ("user__email", "reason")
    readonly_fields = ("created_at", "renewed_at")
    fields = ("user", "reason", "expires_at", "created_by", "created_at", "renewed_at")

    def save_model(self, request, obj, form, change):
        if not obj.reason.strip():
            raise ValueError("A legal hold requires a reason.")
        if obj.expires_at <= timezone.now():
            raise ValueError("A legal hold must have a future expiry.")
        if not change:
            obj.created_by = request.user
        else:
            obj.renewed_at = timezone.now()
        super().save_model(request, obj, form, change)
        # Holds instantly revoke access without deleting the account or content.
        user = obj.user
        user.is_active = False
        user.auth_version += 1
        user.save(update_fields=["is_active", "auth_version"])
        self.message_user(
            request, "Legal hold saved and account access revoked.", messages.SUCCESS
        )


@admin.register(BlobDeletionTask)
class BlobDeletionTaskAdmin(admin.ModelAdmin):
    list_display = (
        "storage_alias",
        "state",
        "attempts",
        "next_attempt_at",
        "alerted_at",
        "redacted_at",
        "created_at",
    )
    list_filter = ("storage_alias", "state")
    # Do not search full object keys or owner IDs from Admin (NF-SEC-048).
    search_fields = ("reason",)
    readonly_fields = tuple(field.name for field in BlobDeletionTask._meta.fields)

    def has_add_permission(self, request):
        return False


@admin.register(BlobDeletionEvent)
class BlobDeletionEventAdmin(admin.ModelAdmin):
    list_display = (
        "storage_alias",
        "object_key_digest",
        "attempt",
        "outcome",
        "created_at",
    )
    list_filter = ("storage_alias", "outcome")
    search_fields = ("object_key_digest", "outcome")
    readonly_fields = tuple(field.name for field in BlobDeletionEvent._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ErasureTombstone, MediaOrphanInventory, RestoreGate)
class ReadOnlyLifecycleAdmin(admin.ModelAdmin):
    readonly_fields = ()

    def get_readonly_fields(self, request, obj=None):
        return tuple(field.name for field in self.model._meta.fields)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AccountErasureRequest)
class AccountErasureRequestAdmin(admin.ModelAdmin):
    """Staff queue: outcome "blocked" rows are erasures that returned 409."""

    list_display = ("user", "outcome", "requested_at", "completed_at")
    list_filter = ("outcome",)
    readonly_fields = ("user", "outcome", "requested_at", "completed_at")

    def has_add_permission(self, request):
        return False
