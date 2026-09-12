from django.urls import path

from apps.listings.views import (
    PublicListingContactView,
    PublicListingDetailView,
    PublicListingListView,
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
