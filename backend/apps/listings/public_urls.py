from django.urls import path

from apps.listings.views import (
    PublicListingContactView,
    PublicListingDetailView,
    PublicListingListView,
    PublicListingPhotoView,
    PublicListingReportView,
)

urlpatterns = [
    path("", PublicListingListView.as_view(), name="public-listings-list"),
    path(
        "<uuid:listing_id>/",
        PublicListingDetailView.as_view(),
        name="public-listings-detail",
    ),
    path(
        "<uuid:listing_id>/photos/<uuid:photo_id>/",
        PublicListingPhotoView.as_view(),
        name="public-listing-photo",
    ),
    path(
        "<uuid:listing_id>/contact/",
        PublicListingContactView.as_view(),
        name="public-listings-contact",
    ),
    path(
        "<uuid:listing_id>/report/",
        PublicListingReportView.as_view(),
        name="public-listings-report",
    ),
]
