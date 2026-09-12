from django.urls import path

from apps.listings.views import PublicListingDetailView, PublicListingListView

urlpatterns = [
    path("", PublicListingListView.as_view(), name="public-listings-list"),
    path(
        "<uuid:listing_id>/",
        PublicListingDetailView.as_view(),
        name="public-listings-detail",
    ),
]
