from django.urls import path

from apps.verification.admin_views import (
    AdminPendingVerificationListView,
    AdminVerificationApproveView,
    AdminVerificationDetailView,
    AdminVerificationFileView,
    AdminVerificationRejectView,
    AdminVerificationRevokeView,
)

urlpatterns = [
    path(
        "pending/",
        AdminPendingVerificationListView.as_view(),
        name="admin-verification-pending",
    ),
    path(
        "<uuid:application_id>/",
        AdminVerificationDetailView.as_view(),
        name="admin-verification-detail",
    ),
    path(
        "<uuid:application_id>/files/<slug:field>/",
        AdminVerificationFileView.as_view(),
        name="admin-verification-file",
    ),
    path(
        "<uuid:application_id>/approve/",
        AdminVerificationApproveView.as_view(),
        name="admin-verification-approve",
    ),
    path(
        "<uuid:application_id>/reject/",
        AdminVerificationRejectView.as_view(),
        name="admin-verification-reject",
    ),
    path(
        "<uuid:application_id>/revoke/",
        AdminVerificationRevokeView.as_view(),
        name="admin-verification-revoke",
    ),
]
