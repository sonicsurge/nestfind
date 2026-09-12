from django.urls import path

from apps.scouts.views import ScoutBriefListView, ScoutBriefStageUpdateView

urlpatterns = [
    path("", ScoutBriefListView.as_view(), name="scout-brief-list"),
    path(
        "<uuid:brief_id>/stage/",
        ScoutBriefStageUpdateView.as_view(),
        name="scout-brief-stage",
    ),
]
