from django.contrib import admin, messages

from apps.verification.models import (
    VerificationApplication,
    VerificationStatus,
    VerificationVaultAccessEvent,
)
from apps.verification.services import approve_application, reject_application


@admin.register(VerificationApplication)
class VerificationApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "status",
        "has_letter",
        "reviewed_by",
        "reviewed_at",
        "created_at",
    )
    list_filter = ("status", "created_at")
    search_fields = ("user__email", "notes")
    readonly_fields = (
        "id",
        "user",
        "id_front",
        "id_back",
        "selfie",
        "approval_letter",
        "status",
        "reviewed_by",
        "reviewed_at",
        "created_at",
        "updated_at",
    )
    fields = (
        "id",
        "user",
        "status",
        "id_front",
        "id_back",
        "selfie",
        "approval_letter",
        "notes",
        "reviewed_by",
        "reviewed_at",
        "created_at",
        "updated_at",
    )
    actions = ("approve_selected", "reject_selected")

    @admin.display(boolean=True, description="Letter")
    def has_letter(self, obj: VerificationApplication) -> bool:
        return obj.has_approval_letter

    @admin.action(description="Approve selected applications")
    def approve_selected(self, request, queryset):
        pending = queryset.filter(status=VerificationStatus.PENDING)
        count = 0
        for application in pending:
            approve_application(application, reviewer=request.user)
            count += 1
        self.message_user(
            request,
            f"Approved {count} application(s).",
            messages.SUCCESS if count else messages.WARNING,
        )

    @admin.action(description="Reject selected applications (requires notes on each)")
    def reject_selected(self, request, queryset):
        pending = queryset.filter(status=VerificationStatus.PENDING)
        rejected = 0
        skipped = 0
        for application in pending:
            if not (application.notes or "").strip():
                skipped += 1
                continue
            reject_application(
                application,
                reviewer=request.user,
                notes=application.notes,
            )
            rejected += 1
        if rejected:
            self.message_user(
                request,
                f"Rejected {rejected} application(s).",
                messages.SUCCESS,
            )
        if skipped:
            self.message_user(
                request,
                f"Skipped {skipped}: add notes on the application before rejecting.",
                messages.ERROR,
            )


@admin.register(VerificationVaultAccessEvent)
class VerificationVaultAccessEventAdmin(admin.ModelAdmin):
    list_display = ("id", "application", "actor", "field", "decision", "created_at")
    list_filter = ("decision", "field")
    search_fields = ("application__id", "actor__email", "request_id")
    readonly_fields = ("id", "application", "actor", "field", "decision", "request_id", "created_at")
    fields = readonly_fields

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return request.method in ("GET", "HEAD")

    def has_delete_permission(self, request, obj=None):
        return False
