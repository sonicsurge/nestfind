"""Commit byte holds before storage writes and compensate on persistence failure."""

from __future__ import annotations

from contextlib import contextmanager

from django.conf import settings
from django.db import transaction
from django.db.models import Sum

from apps.core.media import MediaValidationError
from apps.core.models import ByteReservation, ReservationScope
from apps.core.quotas import (
    assert_bytes_within_quota,
    chat_bytes_for_account,
    chat_bytes_for_brief,
    listing_bytes_for_poster,
    verification_bytes_for_user,
)

_reservation_hook = None
_persistence_hook = None


def set_reservation_hook(hook):
    """Test barrier invoked while the quota row lock is still held."""
    global _reservation_hook
    _reservation_hook = hook


def set_persistence_hook(hook):
    """Test barrier invoked while the listing or thread row lock is still held."""
    global _persistence_hook
    _persistence_hook = hook


def persistence_checkpoint() -> None:
    if _persistence_hook is not None:
        _persistence_hook()


class ReservationSession:
    def __init__(self, row: ByteReservation):
        self.row = row
        self.keys: list[dict[str, str]] = []


def _reserved_bytes(*, scope: str, user_id=None, brief_id=None) -> int:
    qs = ByteReservation.objects.filter(scope=scope)
    if user_id is not None:
        qs = qs.filter(user_id=user_id)
    if brief_id is not None:
        qs = qs.filter(brief_id=brief_id)
    return int(qs.aggregate(total=Sum("byte_count"))["total"] or 0)


def _lock_owner(*, user=None, brief_id=None) -> None:
    if user is not None:
        from apps.accounts.models import User

        User.objects.select_for_update().get(pk=user.pk)
    if brief_id is not None:
        from apps.scouts.models import ScoutBrief

        ScoutBrief.objects.select_for_update().get(pk=brief_id)


def _acquire(*, scope: str, user, brief_id, additional: int, checks) -> ByteReservation:
    if additional < 0:
        raise MediaValidationError("Upload size is invalid.")
    with transaction.atomic():
        _lock_owner(user=user, brief_id=brief_id)
        for used, limit, label in checks:
            current = used() if callable(used) else used
            assert_bytes_within_quota(
                used=current,
                additional=additional,
                limit=limit,
                label=label,
            )
        row = ByteReservation.objects.create(
            scope=scope,
            user=user,
            brief_id=brief_id,
            byte_count=additional,
            storage_keys=[],
        )
        if _reservation_hook is not None:
            _reservation_hook()
    return row


@contextmanager
def verification_byte_reservation(user, additional: int):
    limit = int(getattr(settings, "NESTFIND_QUOTA_VERIFICATION_BYTES", 100 * 1024 * 1024))
    row = _acquire(
        scope=ReservationScope.VERIFICATION,
        user=user,
        brief_id=None,
        additional=additional,
        checks=[
            (
                lambda: verification_bytes_for_user(user.pk)
                + _reserved_bytes(scope=ReservationScope.VERIFICATION, user_id=user.pk),
                limit,
                "Verification",
            )
        ],
    )
    session = ReservationSession(row)
    try:
        yield session
    except Exception:
        _compensate(session)
        raise
    else:
        _release(session)


@contextmanager
def listing_byte_reservation(poster, additional: int):
    limit = int(getattr(settings, "NESTFIND_QUOTA_LISTING_BYTES", 500 * 1024 * 1024))
    row = _acquire(
        scope=ReservationScope.LISTING,
        user=poster,
        brief_id=None,
        additional=additional,
        checks=[
            (
                lambda: listing_bytes_for_poster(poster.pk)
                + _reserved_bytes(scope=ReservationScope.LISTING, user_id=poster.pk),
                limit,
                "Listing media",
            )
        ],
    )
    session = ReservationSession(row)
    try:
        yield session
    except Exception:
        _compensate(session)
        raise
    else:
        _release(session)


@contextmanager
def chat_byte_reservation(*, sender, brief, additional: int):
    brief_limit = int(getattr(settings, "NESTFIND_QUOTA_CHAT_BRIEF_BYTES", 100 * 1024 * 1024))
    account_limit = int(
        getattr(settings, "NESTFIND_QUOTA_CHAT_ACCOUNT_BYTES", 250 * 1024 * 1024)
    )
    row = _acquire(
        scope=ReservationScope.CHAT,
        user=sender,
        brief_id=brief.pk,
        additional=additional,
        checks=[
            (
                lambda: chat_bytes_for_brief(brief.pk)
                + _reserved_bytes(scope=ReservationScope.CHAT, brief_id=brief.pk),
                brief_limit,
                "Chat brief",
            ),
            (
                lambda: chat_bytes_for_account(sender.pk)
                + _reserved_bytes(scope=ReservationScope.CHAT, user_id=sender.pk),
                account_limit,
                "Chat account",
            ),
        ],
    )
    session = ReservationSession(row)
    try:
        yield session
    except Exception:
        _compensate(session)
        raise
    else:
        _release(session)


def ensure_listing_quota(poster, additional: int) -> None:
    """Caller holds the poster row lock for the whole publication write."""
    limit = int(getattr(settings, "NESTFIND_QUOTA_LISTING_BYTES", 500 * 1024 * 1024))
    assert_bytes_within_quota(
        used=listing_bytes_for_poster(poster.pk)
        + _reserved_bytes(scope=ReservationScope.LISTING, user_id=poster.pk),
        additional=additional,
        limit=limit,
        label="Listing media",
    )


def storage_alias(storage) -> str:
    from apps.verification.storage import private_media_storage

    if storage is private_media_storage:
        return "private"
    location = str(getattr(storage, "location", ""))
    private_root = str(getattr(settings, "PRIVATE_MEDIA_ROOT", ""))
    if private_root and location == private_root:
        return "private"
    return "public"


def store_reserved_upload(session: ReservationSession, instance, field_name: str, upload) -> None:
    """Write one blob, record its key durably, and point the unsaved model at it."""
    if upload is None:
        return
    if hasattr(upload, "seek"):
        try:
            upload.seek(0)
        except (OSError, ValueError):
            pass
    field = instance._meta.get_field(field_name)
    raw_name = getattr(upload, "name", None) or "upload.bin"
    filename = field.generate_filename(instance, raw_name)
    stored_name = field.storage.save(filename, upload)
    key = {"alias": storage_alias(field.storage), "name": stored_name}
    session.keys.append(key)
    with transaction.atomic():
        row = ByteReservation.objects.select_for_update().get(pk=session.row.pk)
        keys = list(row.storage_keys or [])
        keys.append(key)
        row.storage_keys = keys
        row.save(update_fields=["storage_keys"])
        session.row.storage_keys = keys
    file_obj = getattr(instance, field_name)
    file_obj.name = stored_name
    file_obj._committed = True


def delete_storage_keys(keys) -> None:
    from apps.lifecycle.services import storage_for_alias, valid_object_key

    for entry in keys or []:
        if not isinstance(entry, dict):
            continue
        alias = str(entry.get("alias") or "")
        name = str(entry.get("name") or "")
        if not valid_object_key(alias, name):
            continue
        storage = storage_for_alias(alias)
        if storage.exists(name):
            storage.delete(name)


def _release(session: ReservationSession) -> None:
    with transaction.atomic():
        ByteReservation.objects.filter(pk=session.row.pk).delete()


def _compensate(session: ReservationSession) -> None:
    delete_storage_keys(session.keys)
    try:
        session.row.refresh_from_db()
    except ByteReservation.DoesNotExist:
        return
    delete_storage_keys(session.row.storage_keys)
    with transaction.atomic():
        ByteReservation.objects.filter(pk=session.row.pk).delete()
