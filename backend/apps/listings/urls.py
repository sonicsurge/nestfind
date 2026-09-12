from django.urls import path

from apps.listings.views import (
    PosterListingDetailView,
    PosterListingListCreateView,
    PosterListingPhotoView,
    PosterListingSubmitView,
)

urlpatterns = [
    path("", PosterListingListCreateView.as_view(), name="poster-listings-list"),
    path(
        "<uuid:listing_id>/",
        PosterListingDetailView.as_view(),
        name="poster-listings-detail",
    ),
    path(
        "<uuid:listing_id>/photos/",
        PosterListingPhotoView.as_view(),
        name="poster-listings-photos",
    ),
    path(
        "<uuid:listing_id>/submit/",
        PosterListingSubmitView.as_view(),
        name="poster-listings-submit",
    ),
]
