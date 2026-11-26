from django.urls import path

from apps.content.views import PublicContentView

urlpatterns = [
    path("", PublicContentView.as_view(), name="content-public"),
]
