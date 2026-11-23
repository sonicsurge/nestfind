"""Sensitive response cache headers (PR-9.28 / NF-SEC-023)."""

from __future__ import annotations

import pytest
from django.http import HttpResponse
from django.test import RequestFactory
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core.middleware import (
    SensitiveResponseHeadersMiddleware,
    response_is_sensitive,
)


def _response_for(path: str, **meta) -> HttpResponse:
    request = RequestFactory().get(path, **meta)
    middleware = SensitiveResponseHeadersMiddleware(lambda req: HttpResponse("ok"))
    return middleware(request)


@pytest.mark.django_db
def test_authenticated_me_is_private_no_store():
    user = User.objects.create_user(
        email="cache-me@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )
    client = APIClient()
    client.force_authenticate(user=user)
    response = client.get(reverse("auth-me"))
    assert response.status_code == 200
    assert response["Cache-Control"] == "private, no-store"
    assert response["Pragma"] == "no-cache"


@pytest.mark.django_db
def test_sensitive_matrix_and_public_listing_passthrough():
    sensitive_paths = [
        "/api/v1/auth/me/",
        "/api/v1/auth/logout/",
        "/api/v1/poster/verification/status/",
        "/api/v1/seeker/briefs/",
        "/api/v1/scout/briefs/",
        "/api/v1/admin/listings/",
        "/api/v1/briefs/11111111-1111-1111-1111-111111111111/messages/",
        "/api/v1/listings/11111111-1111-1111-1111-111111111111/contact/",
        "/api/v1/public/brief-share/example/",
        "/api/v1/auth/password-reset/confirm/",
        "/admin/",
    ]
    for path in sensitive_paths:
        response = _response_for(path)
        assert response["Cache-Control"] == "private, no-store", path
        assert response["Pragma"] == "no-cache", path
    share = _response_for("/api/v1/public/brief-share/example/")
    assert share["Referrer-Policy"] == "no-referrer"
    authorized = _response_for("/api/v1/listings/", HTTP_AUTHORIZATION="Bearer synthetic")
    assert authorized["Cache-Control"] == "private, no-store"
    public = _response_for("/api/v1/listings/")
    assert "Cache-Control" not in public
    health = _response_for("/api/v1/health/")
    assert "Cache-Control" not in health
    assert response_is_sensitive(RequestFactory().get("/api/v1/universities/")) is False
