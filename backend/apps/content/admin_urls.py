from django.urls import path

from apps.content.views import (
    AdminCopyBlockView,
    AdminLegalSectionDetailView,
    AdminLegalSectionListView,
)

urlpatterns = [
    path("sections/", AdminLegalSectionListView.as_view(), name="admin-content-sections"),
    path(
        "sections/<uuid:section_id>/",
        AdminLegalSectionDetailView.as_view(),
        name="admin-content-section-detail",
    ),
    path("<str:key>/", AdminCopyBlockView.as_view(), name="admin-content-detail"),
]
