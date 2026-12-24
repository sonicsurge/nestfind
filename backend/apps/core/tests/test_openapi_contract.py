"""The published API reference must match the code and the real responses."""

import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from jsonschema import Draft202012Validator, FormatChecker
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.listings.models import Listing, ListingStatus, PropertyType
from apps.scouts.models import ScoutBrief
from apps.universities.models import University
from apps.verification.models import VerificationApplication

REPO_ROOT = Path(__file__).resolve().parents[4]
SPEC_PATH = REPO_ROOT / "docs/api/openapi.yaml"
REGENERATE = (
    "python manage.py spectacular --settings=config.openapi_settings "
    "--validate --fail-on-warn --file ../docs/api/openapi.yaml"
)


def test_reference_is_complete_and_up_to_date(tmp_path):
    """Generation fails on an undescribed route, so this also proves completeness."""
    fresh = tmp_path / "openapi.yaml"
    command = [sys.executable, "manage.py", *REGENERATE.split()[2:-1], str(fresh)]
    env = {k: v for k, v in os.environ.items() if k != "DJANGO_SETTINGS_MODULE"}
    result = subprocess.run(
        command, cwd=REPO_ROOT / "backend", env=env, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    assert fresh.read_text() == SPEC_PATH.read_text(), (
        f"docs/api/openapi.yaml is out of date. In backend/, run: {REGENERATE}"
    )


class Api:
    """Calls the API and checks each JSON answer against the reference."""

    def __init__(self):
        self.spec = yaml.safe_load(SPEC_PATH.read_text())
        for schema in self.spec["components"]["schemas"].values():
            # Also catch fields that the API returns but the reference omits.
            if "properties" in schema:
                schema.setdefault("additionalProperties", False)
        self.clients = {}
        self.seen = set()
        self.differences = []

    def client(self, email):
        if email not in self.clients:
            self.clients[email] = APIClient()
            if email:
                self.clients[email].force_authenticate(User.objects.get(email=email))
        return self.clients[email]

    def __call__(self, email, method, path, status=200, data=None, query="", format=None, **ids):
        template = f"/api/v1/{path}"
        operation = self.spec["paths"][template][method]
        url = template.format(**ids) + query
        response = getattr(self.client(email), method)(url, data, format=format)
        assert response.status_code == status, (method, url, getattr(response, "data", None))
        content = operation["responses"][str(status)].get("content", {})
        self.seen.add((template, method))
        if "application/json" not in content:
            assert "json" not in response.get("Content-Type", ""), f"{url} returned JSON"
            return None
        body = response.json()
        schema = {**content["application/json"]["schema"], "components": self.spec["components"]}
        errors = Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(body)
        self.differences += [f"{method} {template}: {e.json_path} {e.message[:160]}" for e in errors]
        return body


@pytest.mark.django_db
def test_real_responses_match_the_reference(tmp_path):
    call_command("seed_demo", credentials_out=str(tmp_path / "logins"))
    api = Api()
    admin, poster, scout, seeker = (
        f"demo.{name}@nestfind.local" for name in ("admin", "poster", "scout", "seeker")
    )
    pending_poster = "demo.poster.pending@nestfind.local"
    public = None
    home = Listing.objects.filter(status=ListingStatus.PUBLISHED, photos__isnull=False).first()
    waiting = Listing.objects.filter(status=ListingStatus.PENDING_REVIEW).first()
    home_ids = {"listing_id": home.id}
    photo_ids = home_ids | {"photo_id": home.photos.first().id}
    # This brief is still at the scouting stage, and its client is set as the seeker.
    seeker = "brian@nestfind.local"
    brief_ids = {"brief_id": ScoutBrief.objects.get(client__email=seeker).id}
    reason = {"reason": "Checked during the contract test."}

    # Browse
    api(public, "get", "health/")
    page = api(public, "get", "listings/", query="?mode=student&page_size=3")
    assert page["count"] > 3
    api(public, "get", "listings/", 400, query="?page=x")
    api(public, "get", "listings/{listing_id}/", **home_ids)
    api(public, "get", "listings/{listing_id}/", 404, listing_id=waiting.id)
    api(public, "get", "listings/{listing_id}/photos/{photo_id}/", **photo_ids)
    api(public, "get", "listings/{listing_id}/contact/", 401, **home_ids)
    api(seeker, "get", "listings/{listing_id}/contact/", 403, **home_ids)
    api(public, "get", "property-types/")
    api(public, "get", "universities/")
    api(public, "get", "content/")
    report = api(seeker, "post", "listings/{listing_id}/report/", 201,
                 {"reason": "fake_listing", "details": "The photos look copied."}, **home_ids)

    # Account
    api(public, "post", "auth/register/", 202, {
        "email": "contract@example.com", "password": "Long-enough-9431", "role": "seeker",
    })
    api(public, "post", "auth/register/", 400, {})
    api(public, "post", "auth/login/", 400, {"email": "contract@example.com", "password": "no"})
    session = api(public, "post", "auth/login/", 200, {
        "email": "contract@example.com", "password": "Long-enough-9431",
    })
    renewed = api(public, "post", "auth/refresh/", 200, {"refresh": session["refresh"]})
    api(public, "post", "auth/refresh/", 401, {"refresh": session["refresh"]})
    api(public, "post", "auth/logout/", 204, {"refresh": renewed["refresh"]})
    api(public, "post", "auth/password-reset/", 200, {"email": "contract@example.com"})
    api(public, "get", "auth/me/", 401)
    api(seeker, "get", "auth/me/")

    # Poster
    api(poster, "get", "poster/verification/status/")
    api(poster, "get", "poster/property-types/")
    api(poster, "get", "poster/listings/")
    draft = api(poster, "post", "poster/listings/", 201, {
        "title": "Contract test flat", "description": "A quiet two-bedroom flat.",
        "property_type_id": str(PropertyType.objects.filter(is_system=True).first().id),
        "rent_ksh": 21000, "location_text": "Kilimani", "visibility": "general",
        "bedrooms": 2, "bathrooms": 1,
    }, format="json")
    draft_ids = {"listing_id": draft["id"]}
    api(poster, "patch", "poster/listings/{listing_id}/", 200, {"rent_ksh": 20000},
        format="json", **draft_ids)
    api(poster, "get", "poster/listings/{listing_id}/", **draft_ids)
    api(poster, "get", "poster/listings/{listing_id}/photos/{photo_id}/preview/", **photo_ids)
    api(pending_poster, "post", "poster/listings/{listing_id}/submit/", 403, **draft_ids)

    # Seeker, scout and chat
    api(seeker, "get", "seeker/briefs/")
    api(seeker, "get", "seeker/briefs/{brief_id}/", **brief_ids)
    link = api(seeker, "post", "seeker/briefs/{brief_id}/share/", **brief_ids)
    api(public, "get", "public/brief-share/{token}/", token=link["token"])
    api(public, "get", "public/brief-share/{token}/", 404, token="unknown")
    api(scout, "get", "scout/briefs/")
    api(scout, "patch", "scout/briefs/{brief_id}/stage/", 200,
        {"stage": "viewings", "notes": "Two flats in Kilimani fit the budget."},
        format="json", **brief_ids)
    soon = (timezone.now() + timedelta(hours=1)).isoformat()
    viewing = api(scout, "post", "scout/briefs/{brief_id}/viewings/", 201, {
        "listing_id": str(home.id), "scheduled_for": soon,
    }, format="json", **brief_ids)
    viewing_ids = brief_ids | {"viewing_id": viewing["id"]}
    api(scout, "post", "scout/briefs/{brief_id}/viewings/{viewing_id}/attend/", 200,
        {"evidence_note": "Met the client at the gate."}, **viewing_ids)
    api(seeker, "post", "seeker/briefs/{brief_id}/viewings/{viewing_id}/confirm/", **viewing_ids)
    api(seeker, "post", "briefs/{brief_id}/chat/", 201, {"body": "Is water included?"},
        format="json", **brief_ids)
    note = SimpleUploadedFile("plan.pdf", _pdf(), content_type="application/pdf")
    sent = api(scout, "post", "briefs/{brief_id}/chat/", 201, {"kind": "file", "file": note},
               format="multipart", **brief_ids)
    api(seeker, "get", "briefs/{brief_id}/chat/", **brief_ids)
    api(seeker, "get", "briefs/{brief_id}/chat/files/{message_id}/",
        message_id=sent["id"], **brief_ids)

    # Staff
    application = VerificationApplication.objects.get(user__email=pending_poster)
    file_ids = {"application_id": application.id, "field": "id_front"}
    api(admin, "get", "admin/verification/pending/")
    api(admin, "get", "admin/verification/{application_id}/", application_id=application.id)
    api(admin, "get", "admin/verification/{application_id}/files/{field}/", **file_ids)
    api(seeker, "get", "admin/verification/pending/", 403)
    api(admin, "get", "admin/listings/pending/")
    api(admin, "get", "admin/listings/published/")
    api(admin, "get", "admin/listings/{listing_id}/", **home_ids)
    api(admin, "get", "admin/listings/disclosure-subjects/", query="?query=demo")
    grants = api(admin, "post", "admin/listings/{listing_id}/disclosure-grants/", 201, {
        "seeker_id": str(User.objects.get(email=seeker).id),
        "assigned_scout_id": str(User.objects.get(email=scout).id),
        "scheduled_for": soon,
    }, format="json", **home_ids)
    api(admin, "get", "admin/listings/{listing_id}/disclosure-grants/", **home_ids)
    api(seeker, "get", "listings/{listing_id}/contact/", **home_ids)
    exact = api(seeker, "get", "listings/{listing_id}/", **home_ids)
    assert exact["pin_precision"] == "exact"
    api(admin, "post", "admin/listings/{listing_id}/disclosure-grants/{grant_id}/revoke/", 200,
        reason, grant_id=grants[0]["id"], **home_ids)
    api(admin, "get", "admin/reports/")
    api(admin, "post", "admin/reports/{report_id}/resolve/", 200,
        {"status": "taken_down", **reason}, report_id=report["id"])
    api(admin, "get", "admin/reports/", query="?status=taken_down")
    api(admin, "get", "admin/briefs/")
    api(admin, "get", "admin/briefs/unassigned/")
    api(admin, "get", "admin/briefs/scouts/")
    api(admin, "post", "admin/briefs/{brief_id}/finance/quote-service-fee/", 200,
        {"amount": "2500.00", **reason}, **brief_ids)
    api(admin, "post", "admin/briefs/{brief_id}/finance/mark-service-fee-paid/", 200, reason,
        **brief_ids)
    api(admin, "get", "admin/universities/")
    api(admin, "patch", "admin/universities/{university_id}/", 200, {"is_active": True},
        format="json", university_id=University.objects.first().id)
    api(admin, "post", "admin/property-types/", 201, {"name": "Loft"})
    api(admin, "get", "admin/property-types/pending/")
    api(admin, "post", "admin/utilities/", 201, {"label": "Solar power"})
    section = api(admin, "post", "admin/content/sections/", 201,
                  {"page": "terms", "heading": "Contract", "body": "A section."})
    api(admin, "delete", "admin/content/sections/{section_id}/", 204, section_id=section["id"])
    api(admin, "get", "admin/security/login-caps/")
    api(admin, "post", "admin/security/login-caps/lookup/", 200, {"email": seeker})

    assert not api.differences, "\n".join(api.differences[:20])
    reads = {(p, "get") for p, methods in api.spec["paths"].items() if "get" in methods}
    assert reads <= api.seen, f"Not exercised: {sorted(reads - api.seen)}"


def _pdf() -> bytes:
    from io import BytesIO

    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    buffer = BytesIO()
    writer.write(buffer)
    return buffer.getvalue()
