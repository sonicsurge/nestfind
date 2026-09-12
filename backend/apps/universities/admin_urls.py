from django.urls import path

from apps.universities.views import (
    AdminUniversityDetailView,
    AdminUniversityListCreateView,
)

urlpatterns = [
    path("", AdminUniversityListCreateView.as_view(), name="admin-universities-list"),
    path(
        "<uuid:university_id>/",
        AdminUniversityDetailView.as_view(),
        name="admin-universities-detail",
    ),
]
