"""Release expired byte reservations without deleting referenced blobs."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.models import ByteReservation
from apps.core.reservations import delete_storage_keys
from apps.lifecycle.services import valid_object_key


def reservation_ttl_seconds() -> int:
    return int(getattr(settings, "NESTFIND_QUOTA_RESERVATION_TTL_SECONDS", 15 * 60))


def storage_key_is_referenced(name: str) -> bool:
    from apps.listings.models import ListingPhoto
    from apps.scouts.models import ChatMessage
    from apps.verification.models import VerificationApplication

    if not name:
        return False
    if VerificationApplication.objects.filter(
        Q(id_front=name) | Q(id_back=name) | Q(selfie=name) | Q(approval_letter=name)
    ).exists():
        return True
    if ListingPhoto.objects.filter(
        Q(image=name)
        | Q(quarantine_image=name)
        | Q(normalized_image=name)
        | Q(published_image=name)
    ).exists():
        return True
    return ChatMessage.objects.filter(attachment=name).exists()


def reconcile_byte_reservations(*, now=None, ttl_seconds: int | None = None, apply: bool = True) -> dict:
    """Drop holds older than the TTL.

    Recorded blobs are deleted only when no model field still references them.
    A referenced key means the upload committed and the hold can be released
    without touching the file. Unrecorded orphan blobs stay with the existing
    dry-run media inventory.
    """
    moment = now or timezone.now()
    ttl = reservation_ttl_seconds() if ttl_seconds is None else int(ttl_seconds)
    cutoff = moment - timedelta(seconds=ttl)
    released = 0
    deleted_blobs = 0
    kept_blobs = 0
    stale = list(ByteReservation.objects.filter(created_at__lt=cutoff).values_list("pk", flat=True))
    for reservation_id in stale:
        with transaction.atomic():
            try:
                row = ByteReservation.objects.select_for_update().get(pk=reservation_id)
            except ByteReservation.DoesNotExist:
                continue
            drop: list[dict[str, str]] = []
            for entry in list(row.storage_keys or []):
                if not isinstance(entry, dict):
                    continue
                alias = str(entry.get("alias") or "")
                name = str(entry.get("name") or "")
                if not valid_object_key(alias, name):
                    continue
                if storage_key_is_referenced(name):
                    kept_blobs += 1
                    continue
                drop.append({"alias": alias, "name": name})
            if apply:
                delete_storage_keys(drop)
                deleted_blobs += len(drop)
                row.delete()
                released += 1
            else:
                deleted_blobs += len(drop)
                released += 1
    return {
        "released": released,
        "deleted_blobs": deleted_blobs,
        "kept_blobs": kept_blobs,
        "apply": apply,
    }
