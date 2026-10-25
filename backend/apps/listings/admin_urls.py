from django.urls import path

from apps.listings.views import (
    AdminListingApproveView,
    AdminListingDetailView,
    AdminListingRejectView,
    AdminPendingListingListView,
)

urlpatterns = [
    path(
        "pending/",
        AdminPendingListingListView.as_view(),
        name="admin-listings-pending",
    ),
    path(
        "<uuid:listing_id>/",
        AdminListingDetailView.as_view(),
        name="admin-listings-detail",
    ),
    path(
        "<uuid:listing_id>/approve/",
        AdminListingApproveView.as_view(),
        name="admin-listings-approve",
    ),
    path(
        "<uuid:listing_id>/reject/",
        AdminListingRejectView.as_view(),
        name="admin-listings-reject",
    ),
]
