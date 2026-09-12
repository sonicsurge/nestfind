from django.urls import path

from apps.scouts.views import (
    AdminAssignScoutView,
    AdminBriefListView,
    AdminBriefPatchView,
    AdminScoutListView,
    AdminUnassignedBriefListView,
)

urlpatterns = [
    path("", AdminBriefListView.as_view(), name="admin-brief-list"),
    path(
        "unassigned/",
        AdminUnassignedBriefListView.as_view(),
        name="admin-brief-unassigned",
    ),
    path("scouts/", AdminScoutListView.as_view(), name="admin-scout-list"),
    path(
        "<uuid:brief_id>/assign-scout/",
        AdminAssignScoutView.as_view(),
        name="admin-brief-assign-scout",
    ),
    path(
        "<uuid:brief_id>/",
        AdminBriefPatchView.as_view(),
        name="admin-brief-patch",
    ),
]
