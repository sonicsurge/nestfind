from django.contrib import admin

from apps.scouts.models import ScoutAuditEvent, ScoutBrief, ScoutStageLog, ViewingRecord


class ReadOnlyAdmin(admin.ModelAdmin):
    """Operational history is reviewed here; domain actions live in the admin API."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ScoutStageLogInline(admin.TabularInline):
    model = ScoutStageLog
    extra = 0
    readonly_fields = ("id", "stage", "notes", "updated_by", "created_at")
    can_delete = False


@admin.register(ScoutBrief)
class ScoutBriefAdmin(ReadOnlyAdmin):
    list_display = (
        "id",
        "client",
        "assigned_scout",
        "current_stage",
        "budget_min_ksh",
        "budget_max_ksh",
        "service_fee_paid",
        "lease_confirmed",
        "share_token_prefix",
        "share_expires_at",
        "created_at",
    )
    list_filter = ("current_stage", "service_fee_paid", "lease_confirmed")
    search_fields = (
        "client__email",
        "assigned_scout__email",
        "preferred_areas",
        "share_token_prefix",
    )
    readonly_fields = (
        "id",
        "share_token_prefix",
        "share_created_at",
        "share_expires_at",
        "created_at",
        "updated_at",
    )
    inlines = (ScoutStageLogInline,)


@admin.register(ScoutStageLog)
class ScoutStageLogAdmin(ReadOnlyAdmin):
    list_display = ("id", "brief", "stage", "updated_by", "created_at")
    list_filter = ("stage",)
    search_fields = ("brief__id", "notes", "updated_by__email")
    readonly_fields = ("id", "brief", "stage", "notes", "updated_by", "created_at")


@admin.register(ViewingRecord)
class ViewingRecordAdmin(ReadOnlyAdmin):
    list_display = ("id", "brief", "status", "completed_at", "client_confirmed_at", "created_at")
    search_fields = ("brief__id", "completed_by__email", "client_confirmed_by__email")
    readonly_fields = (
        "id", "brief", "status", "completed_at", "completed_by", "client_confirmed_at",
        "client_confirmed_by", "evidence_note", "created_at",
    )


@admin.register(ScoutAuditEvent)
class ScoutAuditEventAdmin(ReadOnlyAdmin):
    list_display = ("id", "brief", "action", "actor", "created_at")
    search_fields = ("brief__id", "actor__email", "action")
    readonly_fields = ("id", "brief", "actor", "action", "old_value", "new_value", "reason", "created_at")
