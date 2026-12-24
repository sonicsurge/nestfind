"""Stored-byte accounting for verification, listing, and chat media (ADR-011)."""

from __future__ import annotations

from django.conf import settings
from django.db import transaction

from apps.core.media import MediaValidationError


def _field_size(field) -> int:
    if not field or not getattr(field, "name", ""):
        return 0
    try:
        return int(field.size or 0)
    except (OSError, ValueError, TypeError):
        return 0


def verification_bytes_for_user(user_id) -> int:
    from apps.verification.models import VerificationApplication

    total = 0
    for application in VerificationApplication.objects.filter(user_id=user_id):
        for name in ("id_front", "id_back", "selfie", "approval_letter"):
            total += _field_size(getattr(application, name))
    return total


def listing_bytes_for_poster(user_id) -> int:
    from apps.listings.models import ListingPhoto

    total = 0
    photos = ListingPhoto.objects.filter(listing__poster_id=user_id)
    for photo in photos.iterator():
        for name in ("image", "quarantine_image", "normalized_image", "published_image"):
            total += _field_size(getattr(photo, name))
    return total


def chat_bytes_for_brief(brief_id) -> int:
    from apps.scouts.models import ChatMessage

    total = 0
    messages = ChatMessage.objects.filter(thread__brief_id=brief_id).exclude(attachment="")
    for message in messages.iterator():
        total += _field_size(message.attachment)
    return total


def chat_bytes_for_account(user_id) -> int:
    from apps.scouts.models import ChatMessage

    total = 0
    messages = ChatMessage.objects.filter(sender_id=user_id).exclude(attachment="")
    for message in messages.iterator():
        total += _field_size(message.attachment)
    return total


def assert_bytes_within_quota(*, used: int, additional: int, limit: int, label: str) -> None:
    if additional < 0:
        raise MediaValidationError("Upload size is invalid.")
    if used + additional > limit:
        raise MediaValidationError(f"{label} storage quota exceeded.")


def _reserved_bytes(*, scope: str, user_id=None, brief_id=None) -> int:
    from django.db.models import Sum

    from apps.core.models import ByteReservation

    qs = ByteReservation.objects.filter(scope=scope)
    if user_id is not None:
        qs = qs.filter(user_id=user_id)
    if brief_id is not None:
        qs = qs.filter(brief_id=brief_id)
    return int(qs.aggregate(total=Sum("byte_count"))["total"] or 0)


def assert_verification_quota(user, additional_bytes: int) -> None:
    """Standalone check. Persistence must use verification_byte_reservation."""
    limit = int(getattr(settings, "NESTFIND_QUOTA_VERIFICATION_BYTES", 100 * 1024 * 1024))
    with transaction.atomic():
        from apps.accounts.models import User

        User.objects.select_for_update().get(pk=user.pk)
        used = verification_bytes_for_user(user.pk) + _reserved_bytes(
            scope="verification", user_id=user.pk
        )
        assert_bytes_within_quota(
            used=used,
            additional=additional_bytes,
            limit=limit,
            label="Verification",
        )


def assert_listing_quota(poster, additional_bytes: int) -> None:
    """Standalone check. Persistence must use listing_byte_reservation."""
    limit = int(getattr(settings, "NESTFIND_QUOTA_LISTING_BYTES", 500 * 1024 * 1024))
    with transaction.atomic():
        from apps.accounts.models import User

        User.objects.select_for_update().get(pk=poster.pk)
        used = listing_bytes_for_poster(poster.pk) + _reserved_bytes(
            scope="listing", user_id=poster.pk
        )
        assert_bytes_within_quota(
            used=used,
            additional=additional_bytes,
            limit=limit,
            label="Listing media",
        )


def assert_chat_quotas(*, sender, brief, additional_bytes: int) -> None:
    brief_limit = int(
        getattr(settings, "NESTFIND_QUOTA_CHAT_BRIEF_BYTES", 100 * 1024 * 1024)
    )
    account_limit = int(
        getattr(settings, "NESTFIND_QUOTA_CHAT_ACCOUNT_BYTES", 250 * 1024 * 1024)
    )
    with transaction.atomic():
        from apps.accounts.models import User
        from apps.scouts.models import ScoutBrief

        User.objects.select_for_update().get(pk=sender.pk)
        ScoutBrief.objects.select_for_update().get(pk=brief.pk)
        assert_bytes_within_quota(
            used=chat_bytes_for_brief(brief.pk)
            + _reserved_bytes(scope="chat", brief_id=brief.pk),
            additional=additional_bytes,
            limit=brief_limit,
            label="Chat brief",
        )
        assert_bytes_within_quota(
            used=chat_bytes_for_account(sender.pk)
            + _reserved_bytes(scope="chat", user_id=sender.pk),
            additional=additional_bytes,
            limit=account_limit,
            label="Chat account",
        )
