from django.urls import path

from apps.content.views import AdminUtilityCreateView

urlpatterns = [
    path("", AdminUtilityCreateView.as_view(), name="admin-utilities-create"),
]
