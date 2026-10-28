from django.urls import path

from apps.scouts.views import (
    SeekerBriefDetailView,
    SeekerBriefListCreateView,
    SeekerBriefShareView,
    SeekerViewingConfirmView,
)

urlpatterns = [
    path("", SeekerBriefListCreateView.as_view(), name="seeker-brief-list-create"),
    path("<uuid:brief_id>/", SeekerBriefDetailView.as_view(), name="seeker-brief-detail"),
    path(
        "<uuid:brief_id>/share/",
        SeekerBriefShareView.as_view(),
        name="seeker-brief-share",
    ),
    path("<uuid:brief_id>/viewings/<uuid:viewing_id>/confirm/", SeekerViewingConfirmView.as_view(), name="seeker-viewing-confirm"),
]
