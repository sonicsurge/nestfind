from django.urls import path

from apps.listings.views import (
    AdminPendingPropertyTypeListView,
    AdminPropertyTypeApproveView,
    AdminPropertyTypeCreateView,
    AdminPropertyTypeRejectView,
)

urlpatterns = [
    path("", AdminPropertyTypeCreateView.as_view(), name="admin-property-types-create"),
    path(
        "pending/",
        AdminPendingPropertyTypeListView.as_view(),
        name="admin-property-types-pending",
    ),
    path(
        "<uuid:type_id>/approve/",
        AdminPropertyTypeApproveView.as_view(),
        name="admin-property-types-approve",
    ),
    path(
        "<uuid:type_id>/reject/",
        AdminPropertyTypeRejectView.as_view(),
        name="admin-property-types-reject",
    ),
]
