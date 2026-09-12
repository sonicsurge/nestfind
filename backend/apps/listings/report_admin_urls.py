from django.urls import path

from apps.listings.views import AdminReportListView, AdminReportResolveView

urlpatterns = [
    path(
        "",
        AdminReportListView.as_view(),
        name="admin-reports-list",
    ),
    path(
        "<uuid:report_id>/resolve/",
        AdminReportResolveView.as_view(),
        name="admin-reports-resolve",
    ),
]
