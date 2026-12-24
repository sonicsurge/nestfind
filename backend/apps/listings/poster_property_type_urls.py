from django.urls import path

from apps.listings.views import PosterPropertyTypeListView

urlpatterns = [
    path("", PosterPropertyTypeListView.as_view(), name="poster-property-types-list"),
]
