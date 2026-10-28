from django.contrib import admin

from apps.scouts.models import ScoutBrief, ScoutStageLog


class ScoutStageLogInline(admin.TabularInline):
    model = ScoutStageLog
    extra = 0
    readonly_fields = ("id", "stage", "notes", "updated_by", "created_at")
    can_delete = False


@admin.register(ScoutBrief)
class ScoutBriefAdmin(admin.ModelAdmin):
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
class ScoutStageLogAdmin(admin.ModelAdmin):
    list_display = ("id", "brief", "stage", "updated_by", "created_at")
    list_filter = ("stage",)
    search_fields = ("brief__id", "notes", "updated_by__email")
    readonly_fields = ("id", "created_at")
