"""PR-9.54: ensure_disk_headroom measures the private media volume.

Finding NF-SEC-059 (Low, conditional): the guard called shutil.disk_usage on
MEDIA_ROOT only.  Every upload is written to PRIVATE_MEDIA_ROOT; a full private
vault was never measured, so an upload could return 201 and then fail at write.

Port of the round-1 reproducing test (test_NFSEC059_disk_guard_ignores_private_
vault_volume_open), inverted to assert the secure behaviour.
"""

from __future__ import annotations

import io
from types import SimpleNamespace

import pytest
from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from PIL import Image
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.core import media
from apps.listings.models import Listing, ListingPhoto, ListingStatus, PropertyType
from apps.scouts.models import ScoutBrief, ScoutStage
from apps.verification.models import VerificationApplication

PW = "DiskGuardTestPass!2026"


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _png(size=(16, 16), name="a.png"):
    buf = io.BytesIO()
    Image.new("RGB", size, color=(10, 20, 30)).save(buf, format="PNG")
    buf.seek(0)
    from django.core.files.uploadedfile import SimpleUploadedFile

    return SimpleUploadedFile(name, buf.read(), content_type="image/png")


def _login(user, password=PW):
    c = APIClient()
    r = c.post(reverse("auth-login"), {"email": user.email, "password": password}, format="json")
    assert r.status_code == 200, r.content
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
    return c


def _full_private_fake(private_root):
    """Return a disk_usage replacement that reports 0 bytes free on the private root."""
    measured = []
    private_root_str = str(private_root)

    def fake_usage(path):
        measured.append(str(path))
        free = 0 if str(path).startswith(private_root_str) else 10**12
        return SimpleNamespace(free=free, total=10**12, used=0)

    return fake_usage, measured


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def ptype(db):
    return PropertyType.objects.create(
        name="DiskGuardType", slug="disk-guard-type", is_system=True
    )


@pytest.fixture
def verified_poster(db):
    return User.objects.create_user(
        email="diskguard.poster@test.invalid",
        password=PW,
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )


@pytest.fixture
def unverified_poster(db):
    return User.objects.create_user(
        email="diskguard.unverified@test.invalid",
        password=PW,
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=False,
    )


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="diskguard.seeker@test.invalid",
        password=PW,
        role=Role.SEEKER,
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="diskguard.scout@test.invalid",
        password=PW,
        role=Role.SCOUT,
    )


@pytest.fixture
def draft_listing(verified_poster, ptype):
    return Listing.objects.create(
        poster=verified_poster,
        title="Draft",
        property_type=ptype,
        rent_ksh=10000,
        location_text="Synthetic area",
        status=ListingStatus.DRAFT,
    )


@pytest.fixture
def assigned_brief(seeker, scout):
    brief = ScoutBrief.objects.create(
        client=seeker,
        budget_min_ksh=5000,
        budget_max_ksh=20000,
        preferred_areas="Kilimani",
        assigned_scout=scout,
        current_stage=ScoutStage.SCOUTING,
    )
    return brief


# ---------------------------------------------------------------------------
# Reproducing test (ported from round-1 open test, inverted)
#
# Original audit assertion: r.status_code == 201
# Secure assertion: r.status_code == 503
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_private_volume_full_photo_upload_returns_503(
    verified_poster, draft_listing, monkeypatch
):
    """Private vault full: listing photo upload must return 503 (not 201).

    Ports test_NFSEC059_disk_guard_ignores_private_vault_volume_open
    with the assertion inverted to the secure expectation.
    """
    private_root = str(settings.PRIVATE_MEDIA_ROOT)
    fake_usage, measured = _full_private_fake(private_root)
    monkeypatch.setattr(media.shutil, "disk_usage", fake_usage)

    c = _login(verified_poster)
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        r = c.post(
            reverse("poster-listings-photos", args=[draft_listing.id]),
            {"image": _png()},
            format="multipart",
        )

    assert r.status_code == 503, r.content
    # The guard must have probed a path under the private root.
    assert measured, "disk_usage was never called"
    assert any(p.startswith(private_root) for p in measured), (
        f"No path under PRIVATE_MEDIA_ROOT was measured; probed: {measured}"
    )
    # No ListingPhoto row or blob should be created.
    assert not ListingPhoto.objects.filter(listing=draft_listing).exists()


@pytest.mark.django_db
def test_private_volume_full_verification_upload_returns_503(
    unverified_poster, monkeypatch
):
    """Private vault full: verification apply must return 503."""
    private_root = str(settings.PRIVATE_MEDIA_ROOT)
    fake_usage, measured = _full_private_fake(private_root)
    monkeypatch.setattr(media.shutil, "disk_usage", fake_usage)

    c = _login(unverified_poster)
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        r = c.post(
            reverse("verification-apply"),
            {
                "id_front": _png(name="front.png"),
                "id_back": _png(name="back.png"),
                "selfie": _png(name="selfie.png"),
            },
            format="multipart",
        )

    assert r.status_code == 503, r.content
    assert measured and any(p.startswith(private_root) for p in measured), (
        f"No path under PRIVATE_MEDIA_ROOT was measured; probed: {measured}"
    )
    assert not VerificationApplication.objects.filter(user=unverified_poster).exists()


@pytest.mark.django_db
def test_private_volume_full_chat_attachment_returns_503(
    seeker, assigned_brief, monkeypatch
):
    """Private vault full: scout-brief chat attachment upload must return 503."""
    private_root = str(settings.PRIVATE_MEDIA_ROOT)
    fake_usage, measured = _full_private_fake(private_root)
    monkeypatch.setattr(media.shutil, "disk_usage", fake_usage)

    c = _login(seeker)
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        r = c.post(
            reverse("brief-chat", kwargs={"brief_id": assigned_brief.id}),
            {"kind": "image", "file": _png(name="chat.png")},
            format="multipart",
        )

    assert r.status_code == 503, r.content
    assert measured and any(p.startswith(private_root) for p in measured), (
        f"No path under PRIVATE_MEDIA_ROOT was measured; probed: {measured}"
    )


@pytest.mark.django_db
def test_both_volumes_healthy_photo_upload_succeeds(
    verified_poster, draft_listing, monkeypatch
):
    """Both volumes healthy: listing photo upload still returns 201."""
    measured = []

    def all_healthy(path):
        measured.append(str(path))
        return SimpleNamespace(free=10**12, total=10**12, used=0)

    monkeypatch.setattr(media.shutil, "disk_usage", all_healthy)

    c = _login(verified_poster)
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        r = c.post(
            reverse("poster-listings-photos", args=[draft_listing.id]),
            {"image": _png()},
            format="multipart",
        )

    assert r.status_code == 201, r.content
    assert ListingPhoto.objects.filter(listing=draft_listing).exists()


@pytest.mark.django_db
def test_no_root_measurable_returns_503(verified_poster, draft_listing, monkeypatch):
    """When disk_usage raises OSError for every probe, guard fails closed (503)."""

    def always_fail(path):
        raise OSError("synthetic unavailable")

    monkeypatch.setattr(media.shutil, "disk_usage", always_fail)
    # Also make os.path.isdir return False so every probe walks up to "/",
    # then patch "/" measurement to also fail.
    real_isdir = media.os.path.isdir

    def _isdir(p):
        # Allow "/" itself through so the while loop terminates.
        if str(p) == "/":
            return True
        return real_isdir(p)

    monkeypatch.setattr(media.os.path, "isdir", _isdir)

    c = _login(verified_poster)
    with override_settings(NESTFIND_MEDIA_MIN_FREE_BYTES=10 * 1024 * 1024):
        r = c.post(
            reverse("poster-listings-photos", args=[draft_listing.id]),
            {"image": _png()},
            format="multipart",
        )

    assert r.status_code == 503, r.content
