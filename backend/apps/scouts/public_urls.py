from django.urls import path

from apps.scouts.views import PublicBriefShareView

urlpatterns = [
    path(
        "brief-share/<str:token>/",
        PublicBriefShareView.as_view(),
        name="public-brief-share",
    ),
]
