"""Concurrent quota, rollback, and derivative accounting (PR-9.27 / NF-SEC-036)."""

from __future__ import annotations

import threading
from datetime import timedelta
from io import BytesIO

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection
from django.utils import timezone
from PIL import Image
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.accounts.models import Role, User
from apps.core.media import normalize_public_image
from apps.core.models import ByteReservation
from apps.core.reconciliation import reconcile_byte_reservations
from apps.core.reservations import set_persistence_hook, set_reservation_hook
from apps.listings.models import Listing, ListingPhoto, ListingStatus, PropertyType
from apps.listings.serializers import ListingPhotoUploadSerializer
from apps.listings.services import publish_listing_media
from apps.scouts import chat_services
from apps.scouts.models import ChatMessage, ScoutBrief, ScoutStage
from apps.verification.models import VerificationApplication
from apps.verification.serializers import VerificationApplySerializer
from apps.verification.storage import private_media_storage


def _png_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (12, 12), color=(20, 90, 40)).save(buf, format="PNG")
    return buf.getvalue()


def _upload(name: str, payload: bytes) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, payload, content_type="image/png")


def _user(email: str, role: str) -> User:
    return User.objects.create_user(
        email=email,
        password="StrongPass123!",
        role=role,
        poster_type="landlord" if role == Role.POSTER else None,
    )


def _apply(user, payload: bytes):
    request = APIRequestFactory().post("/api/v1/poster/verification/apply/")
    request.user = user
    serializer = VerificationApplySerializer(
        data={
            "id_front": _upload("front.png", payload),
            "id_back": _upload("back.png", payload),
            "selfie": _upload("selfie.png", payload),
        },
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    return serializer.save()


def _listing(poster) -> Listing:
    property_type = PropertyType.objects.create(name="Bedsitter", slug=f"bedsitter-{poster.pk}")
    return Listing.objects.create(
        poster=poster,
        title="Synthetic room",
        property_type=property_type,
        rent_ksh=10000,
        location_text="Kilimani",
        status=ListingStatus.DRAFT,
    )


def _upload_photo(listing, payload: bytes):
    request = APIRequestFactory().post("/photos/")
    force_authenticate(request, user=listing.poster)
    serializer = ListingPhotoUploadSerializer(
        data={"image": _upload("room.png", payload)},
        context={"listing": listing, "request": request},
    )
    serializer.is_valid(raise_exception=True)
    return serializer.save()


@pytest.fixture(autouse=True)
def _clear_hooks():
    yield
    set_reservation_hook(None)
    set_persistence_hook(None)


@pytest.mark.django_db(transaction=True)
def test_concurrent_verification_uploads_share_one_quota(settings):
    payload = _png_bytes()
    settings.NESTFIND_QUOTA_VERIFICATION_BYTES = len(payload) * 3
    user = _user("quota-verify@example.com", Role.POSTER)
    release = threading.Event()
    holding = threading.Event()
    state = {"holders": 0}

    def hook():
        state["holders"] += 1
        if state["holders"] == 1:
            holding.set()
            assert release.wait(10)

    set_reservation_hook(hook)
    results = []

    def run(label):
        try:
            _apply(user, payload)
            results.append(f"{label}:ok")
        except Exception as exc:
            text = str(exc)
            assert "quota" in text.lower()
            assert str(settings.NESTFIND_QUOTA_VERIFICATION_BYTES) not in text
            results.append(f"{label}:denied")
        finally:
            connection.close()

    first = threading.Thread(target=run, args=("a",))
    second = threading.Thread(target=run, args=("b",))
    first.start()
    assert holding.wait(10)
    second.start()
    second.join(0.4)
    assert second.is_alive()
    assert state["holders"] == 1
    release.set()
    first.join(10)
    second.join(10)
    assert sorted(results) == ["a:ok", "b:denied"]
    assert VerificationApplication.objects.filter(user=user).count() == 1
    assert ByteReservation.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_verification_database_failure_deletes_blob_and_reservation(settings):
    payload = _png_bytes()
    settings.NESTFIND_QUOTA_VERIFICATION_BYTES = 10 * 1024 * 1024
    user = _user("quota-rollback@example.com", Role.POSTER)
    original = VerificationApplication.save

    def fail_save(self, *args, **kwargs):
        raise IntegrityError("forced")

    VerificationApplication.save = fail_save
    try:
        with pytest.raises(DRFValidationError):
            _apply(user, payload)
    finally:
        VerificationApplication.save = original
    assert ByteReservation.objects.count() == 0
    assert VerificationApplication.objects.count() == 0
    _apply(user, payload)
    assert VerificationApplication.objects.filter(user=user).count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_listing_photo_count(settings):
    settings.NESTFIND_QUOTA_LISTING_BYTES = 50 * 1024 * 1024
    poster = _user("quota-photos@example.com", Role.POSTER)
    listing = _listing(poster)
    payload = _png_bytes()
    original_max = ListingPhoto.MAX_PHOTOS
    ListingPhoto.MAX_PHOTOS = 1
    release = threading.Event()
    holding = threading.Event()
    state = {"holders": 0}

    def hook():
        state["holders"] += 1
        if state["holders"] == 1:
            holding.set()
            assert release.wait(10)

    set_persistence_hook(hook)
    results = []

    def run(label):
        try:
            _upload_photo(listing, payload)
            results.append(f"{label}:ok")
        except Exception as exc:
            assert "At most" in str(exc)
            results.append(f"{label}:denied")
        finally:
            connection.close()

    try:
        first = threading.Thread(target=run, args=("a",))
        second = threading.Thread(target=run, args=("b",))
        first.start()
        assert holding.wait(10)
        second.start()
        second.join(0.4)
        assert second.is_alive()
        assert state["holders"] == 1
        release.set()
        first.join(10)
        second.join(10)
    finally:
        ListingPhoto.MAX_PHOTOS = original_max
    assert sorted(results) == ["a:ok", "b:denied"]
    assert listing.photos.count() == 1
    assert ByteReservation.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_publication_at_quota_boundary_writes_no_derivative(settings):
    poster = _user("quota-publish@example.com", Role.POSTER)
    listing = _listing(poster)
    payload = _png_bytes()
    photo = ListingPhoto(listing=listing, sort_order=0)
    upload = _upload("room.png", payload)
    photo.normalized_image.save("normalized.jpg", normalize_public_image(upload), save=True)
    derivative_size = photo.normalized_image.size
    settings.NESTFIND_QUOTA_LISTING_BYTES = photo.normalized_image.size + derivative_size - 1
    with pytest.raises(ValueError, match="quota"):
        publish_listing_media(listing)
    photo.refresh_from_db()
    assert not photo.published_image
    assert ByteReservation.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_publication_database_failure_deletes_derivative(settings):
    settings.NESTFIND_QUOTA_LISTING_BYTES = 50 * 1024 * 1024
    poster = _user("quota-publish-rollback@example.com", Role.POSTER)
    listing = _listing(poster)
    photo = ListingPhoto(listing=listing, sort_order=0)
    photo.normalized_image.save(
        "normalized.jpg", normalize_public_image(_upload("room.png", _png_bytes())), save=True
    )
    names: list[str] = []
    original = ListingPhoto.save

    def fail_published(self, *args, **kwargs):
        if kwargs.get("update_fields") == ["published_image"]:
            names.append(self.published_image.name)
            raise IntegrityError("forced")
        return original(self, *args, **kwargs)

    ListingPhoto.save = fail_published
    try:
        with pytest.raises(IntegrityError):
            publish_listing_media(listing)
    finally:
        ListingPhoto.save = original
    assert names
    assert all(not private_media_storage.exists(name) for name in names)
    photo.refresh_from_db()
    assert not photo.published_image


@pytest.mark.django_db(transaction=True)
def test_concurrent_chat_bytes_and_message_count(settings):
    payload = _png_bytes()
    settings.NESTFIND_QUOTA_CHAT_BRIEF_BYTES = len(payload)
    settings.NESTFIND_QUOTA_CHAT_ACCOUNT_BYTES = len(payload) * 4
    client = _user("quota-client@example.com", Role.SEEKER)
    scout = _user("quota-scout@example.com", Role.SCOUT)
    brief = ScoutBrief.objects.create(
        client=client,
        assigned_scout=scout,
        budget_min_ksh=10000,
        budget_max_ksh=20000,
        preferred_areas="Kilimani",
        current_stage=ScoutStage.SCOUTING,
    )
    thread = chat_services.get_or_create_thread(brief)
    release = threading.Event()
    holding = threading.Event()
    state = {"holders": 0}

    def hook():
        state["holders"] += 1
        if state["holders"] == 1:
            holding.set()
            assert release.wait(10)

    set_reservation_hook(hook)
    results = []

    def send(label):
        try:
            chat_services.post_attachment_message(
                thread=thread,
                sender=client,
                upload=_upload(f"{label}.png", payload),
                kind="image",
            )
            results.append(f"{label}:ok")
        except Exception as exc:
            assert "quota" in str(exc).lower()
            results.append(f"{label}:denied")
        finally:
            connection.close()

    first = threading.Thread(target=send, args=("a",))
    second = threading.Thread(target=send, args=("b",))
    first.start()
    assert holding.wait(10)
    second.start()
    second.join(0.4)
    assert second.is_alive()
    assert state["holders"] == 1
    release.set()
    first.join(10)
    second.join(10)
    assert sorted(results) == ["a:ok", "b:denied"]
    assert ChatMessage.objects.filter(thread=thread).count() == 1

    chat_services.CHAT_MAX_MESSAGES_PER_BRIEF = 2
    release2 = threading.Event()
    holding2 = threading.Event()
    state2 = {"holders": 0}

    def count_hook():
        state2["holders"] += 1
        if state2["holders"] == 1:
            holding2.set()
            assert release2.wait(10)

    set_reservation_hook(None)
    set_persistence_hook(count_hook)
    count_results = []

    def post_text(label):
        try:
            chat_services.post_text_message(thread=thread, sender=client, body=f"note {label}")
            count_results.append(f"{label}:ok")
        except Exception as exc:
            assert "maximum" in str(exc).lower()
            count_results.append(f"{label}:denied")
        finally:
            connection.close()

    try:
        third = threading.Thread(target=post_text, args=("c",))
        fourth = threading.Thread(target=post_text, args=("d",))
        third.start()
        assert holding2.wait(10)
        fourth.start()
        fourth.join(0.4)
        assert fourth.is_alive()
        assert state2["holders"] == 1
        release2.set()
        third.join(10)
        fourth.join(10)
    finally:
        chat_services.CHAT_MAX_MESSAGES_PER_BRIEF = 5000
    assert sorted(count_results) == ["c:ok", "d:denied"]
    assert ChatMessage.objects.filter(thread=thread).count() == 2
    assert ByteReservation.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_reconcile_expired_reservation_keeps_referenced_blob_only():
    user = _user("quota-reconcile@example.com", Role.POSTER)
    payload = _png_bytes()
    application = _apply(user, payload)
    referenced = application.id_front.name
    orphan = private_media_storage.save(
        "verification/reconcile/orphan.png", ContentFile(payload)
    )
    stale = timezone.now() - timedelta(hours=1)
    referenced_hold = ByteReservation.objects.create(
        scope="verification",
        user=user,
        byte_count=10,
        storage_keys=[{"alias": "private", "name": referenced}],
    )
    orphan_hold = ByteReservation.objects.create(
        scope="verification",
        user=user,
        byte_count=10,
        storage_keys=[{"alias": "private", "name": orphan}],
    )
    fresh = ByteReservation.objects.create(
        scope="verification",
        user=user,
        byte_count=10,
        storage_keys=[],
    )
    ByteReservation.objects.filter(pk__in=[referenced_hold.pk, orphan_hold.pk]).update(
        created_at=stale
    )
    preview = reconcile_byte_reservations(ttl_seconds=60, apply=False)
    assert preview["released"] == 2
    assert private_media_storage.exists(orphan)
    applied = reconcile_byte_reservations(ttl_seconds=60, apply=True)
    assert applied["released"] == 2
    assert applied["kept_blobs"] == 1
    assert private_media_storage.exists(referenced)
    assert not private_media_storage.exists(orphan)
    assert ByteReservation.objects.filter(pk=fresh.pk).exists()
    assert not ByteReservation.objects.filter(pk__in=[referenced_hold.pk, orphan_hold.pk]).exists()


@pytest.mark.django_db(transaction=True)
def test_reconcile_byte_reservations_command_is_idempotent():
    """PR-9.43: the 15-minute timer may re-run; a second run releases nothing."""
    from django.core.management import call_command

    user = _user("quota-reconcile-cmd@example.com", Role.POSTER)
    hold = ByteReservation.objects.create(
        scope="verification", user=user, byte_count=10, storage_keys=[]
    )
    ByteReservation.objects.filter(pk=hold.pk).update(
        created_at=timezone.now() - timedelta(hours=1)
    )
    call_command("reconcile_byte_reservations")
    assert not ByteReservation.objects.filter(pk=hold.pk).exists()
    call_command("reconcile_byte_reservations")
    assert ByteReservation.objects.count() == 0
