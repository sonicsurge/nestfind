from django.urls import path

from apps.listings.views import PropertyTypeListView

urlpatterns = [
    path("", PropertyTypeListView.as_view(), name="property-types-list"),
]
