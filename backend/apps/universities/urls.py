from django.urls import path

from apps.universities.views import UniversityListView

urlpatterns = [
    path("", UniversityListView.as_view(), name="universities-list"),
]
