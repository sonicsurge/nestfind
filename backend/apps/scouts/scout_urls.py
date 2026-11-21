from django.urls import path

from apps.scouts.views import (
    ScoutBriefListView,
    ScoutBriefStageUpdateView,
    ScoutViewingAttendView,
    ScoutViewingCreateView,
)

urlpatterns = [
    path("", ScoutBriefListView.as_view(), name="scout-brief-list"),
    path(
        "<uuid:brief_id>/stage/",
        ScoutBriefStageUpdateView.as_view(),
        name="scout-brief-stage",
    ),
    path(
        "<uuid:brief_id>/viewings/",
        ScoutViewingCreateView.as_view(),
        name="scout-viewing-create",
    ),
    path(
        "<uuid:brief_id>/viewings/<uuid:viewing_id>/attend/",
        ScoutViewingAttendView.as_view(),
        name="scout-viewing-attend",
    ),
]
