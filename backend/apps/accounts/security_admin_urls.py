from django.urls import path

from apps.accounts.security_admin_views import LoginCapListView, LoginCapLookupView

urlpatterns = [
    path("login-caps/", LoginCapListView.as_view(), name="admin-security-login-caps"),
    path(
        "login-caps/lookup/",
        LoginCapLookupView.as_view(),
        name="admin-security-login-caps-lookup",
    ),
]
