"""Settings used only to generate docs/api/openapi.yaml. Never used by a server.

    python manage.py spectacular --settings=config.openapi_settings \\
        --validate --fail-on-warn --file ../docs/api/openapi.yaml

drf-spectacular is a development dependency, so the live application neither
installs it nor exposes a schema endpoint.
"""

import os

os.environ["NESTFIND_LOAD_DOTENV"] = "0"

from .settings import *  # noqa: E402, F403
from .settings import INSTALLED_APPS, REST_FRAMEWORK  # noqa: E402

INSTALLED_APPS = [*INSTALLED_APPS, "drf_spectacular"]
REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Nestfind API",
    "VERSION": "1.0.0",
    "OAS_VERSION": "3.1.0",
    "DESCRIPTION": (
        "REST API behind the Nestfind web app.\n\n"
        "**Signing in.** Browsers never hold a token. The Next.js server keeps the "
        "access and refresh tokens in `HttpOnly` cookies and adds the "
        "`Authorization` header itself. The `bearerAuth` scheme below describes the "
        "private connection between Next.js and Django.\n\n"
        "**Writing from a browser.** Requests that change data also need the "
        "`x-nestfind-csrf` header, with the value of the `nestfind_csrf` cookie.\n\n"
        "**Errors.** Every error is JSON. Most have one `detail` message; invalid "
        "input returns a list of messages per field."
    ),
    "LICENSE": {
        "name": "View and evaluate only",
        "url": "https://github.com/sonicsurge/nestfind/blob/main/LICENSE",
    },
    "SERVERS": [{"url": "http://localhost:3000", "description": "Local demo"}],
    "SERVE_INCLUDE_SCHEMA": False,
    "SORT_OPERATIONS": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "RoleEnum": "apps.accounts.models.Role",
        "VerificationStatusEnum": "apps.verification.models.VerificationStatus",
        "ListingStatusEnum": "apps.listings.models.ListingStatus",
        "PropertyTypeStatusEnum": "apps.listings.models.PropertyTypeStatus",
        "ReportStatusEnum": "apps.listings.models.ReportStatus",
        "ViewingStatusEnum": "apps.scouts.models.ViewingStatus",
        "ScoutStageEnum": "apps.scouts.models.ScoutStage",
    },
    "PREPROCESSING_HOOKS": ["config.openapi.require_every_operation"],
    "TAGS": [
        {"name": "Browse", "description": "Public listings, filters and site text."},
        {"name": "Account", "description": "Registration, sessions, reset and erasure."},
        {"name": "Poster", "description": "A landlord's listings, photos and ID check."},
        {"name": "Seeker", "description": "Housing briefs and guardian share links."},
        {"name": "Scout", "description": "Assigned briefs, stages and viewings."},
        {"name": "Chat", "description": "One thread per brief, for client and scout."},
        {"name": "Staff: trust", "description": "Verification, moderation and reports."},
        {"name": "Staff: briefs", "description": "Scout assignment, fees and leases."},
        {"name": "Staff: site", "description": "Editable text and catalogues."},
        {"name": "System", "description": "Health check."},
    ],
}
