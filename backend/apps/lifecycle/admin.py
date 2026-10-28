from django.contrib import admin, messages
from django.utils import timezone

from .models import (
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
        "object_key",
        "state",
        "attempts",
        "next_attempt_at",
        "created_at",
    )
    list_filter = ("storage_alias", "state")
    search_fields = ("object_key", "owner_id")
    readonly_fields = tuple(field.name for field in BlobDeletionTask._meta.fields)

    def has_add_permission(self, request):
        return False


@admin.register(BlobDeletionEvent)
class BlobDeletionEventAdmin(admin.ModelAdmin):
    list_display = ("storage_alias", "object_key", "attempt", "outcome", "created_at")
    list_filter = ("storage_alias", "outcome")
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
