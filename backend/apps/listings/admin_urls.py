from django.urls import path

from apps.listings.views import (
    AdminDisclosureGrantRevokeView,
    AdminDisclosureSubjectSearchView,
    AdminListingApproveView,
    AdminListingDetailView,
    AdminListingDisclosureGrantView,
    AdminListingRejectView,
    AdminPendingListingListView,
    AdminPublishedListingListView,
)

urlpatterns = [
    path("published/", AdminPublishedListingListView.as_view(), name="admin-listings-published"),
    path("disclosure-subjects/", AdminDisclosureSubjectSearchView.as_view(), name="admin-disclosure-subjects"),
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
        "<uuid:listing_id>/disclosure-grants/",
        AdminListingDisclosureGrantView.as_view(),
        name="admin-listing-disclosure-grants",
    ),
    path(
        "<uuid:listing_id>/disclosure-grants/<uuid:grant_id>/revoke/",
        AdminDisclosureGrantRevokeView.as_view(),
        name="admin-listing-disclosure-grant-revoke",
    ),
    path(
        "<uuid:listing_id>/reject/",
        AdminListingRejectView.as_view(),
        name="admin-listings-reject",
    ),
]
