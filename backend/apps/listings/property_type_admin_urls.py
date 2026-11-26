from django.urls import path

from apps.listings.views import AdminPropertyTypeCreateView

urlpatterns = [
    path("", AdminPropertyTypeCreateView.as_view(), name="admin-property-types-create"),
]
