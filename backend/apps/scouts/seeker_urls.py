from django.urls import path

from apps.scouts.views import SeekerBriefDetailView, SeekerBriefListCreateView

urlpatterns = [
    path("", SeekerBriefListCreateView.as_view(), name="seeker-brief-list-create"),
    path("<uuid:brief_id>/", SeekerBriefDetailView.as_view(), name="seeker-brief-detail"),
]
