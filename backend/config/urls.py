"""URL configuration for Nestfind."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("apps.core.urls")),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path(
        "api/v1/poster/verification/",
        include("apps.verification.urls"),
    ),
    path(
        "api/v1/admin/verification/",
        include("apps.verification.admin_urls"),
    ),
    path("api/v1/universities/", include("apps.universities.urls")),
    path("api/v1/admin/universities/", include("apps.universities.admin_urls")),
    path("api/v1/content/", include("apps.content.urls")),
    path("api/v1/admin/content/", include("apps.content.admin_urls")),
    path("api/v1/admin/utilities/", include("apps.content.utility_admin_urls")),
    path("api/v1/property-types/", include("apps.listings.property_type_urls")),
    path("api/v1/poster/property-types/", include("apps.listings.poster_property_type_urls")),
    path(
        "api/v1/admin/property-types/",
        include("apps.listings.property_type_admin_urls"),
    ),
    path("api/v1/listings/", include("apps.listings.public_urls")),
    path("api/v1/poster/listings/", include("apps.listings.urls")),
    path("api/v1/admin/listings/", include("apps.listings.admin_urls")),
    path("api/v1/admin/reports/", include("apps.listings.report_admin_urls")),
    path("api/v1/admin/security/", include("apps.accounts.security_admin_urls")),
    path("api/v1/seeker/briefs/", include("apps.scouts.seeker_urls")),
    path("api/v1/scout/briefs/", include("apps.scouts.scout_urls")),
    path("api/v1/admin/briefs/", include("apps.scouts.admin_urls")),
    path("api/v1/briefs/", include("apps.scouts.chat_urls")),
    path("api/v1/public/", include("apps.scouts.public_urls")),
]
