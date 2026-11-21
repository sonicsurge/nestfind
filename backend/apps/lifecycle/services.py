from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.lifecycle.models import (
    AccountErasureRequest,
    BlobDeletionEvent,
    BlobDeletionTask,
    DeletionState,
    ErasureTombstone,
    LegalHold,
    MediaOrphanInventory,
)

logger = logging.getLogger("nestfind.lifecycle")

MAX_ATTEMPTS = 5
DEAD_LETTER_ALERT_DAYS = 30
ORPHAN_APPLIED_RETENTION_DAYS = 7
ORPHAN_UNRESOLVED_RETENTION_DAYS = 30
ALLOWED_STORAGE = {
    "private": ("verification/", "chat/", "listing-media/"),
    "public": ("listings/",),
}


def storage_for_alias(alias: str):
    if alias == "private":
        from apps.verification.storage import private_media_storage

        return private_media_storage
    if alias == "public":
        from django.core.files.storage import default_storage

        return default_storage
    raise ValueError("Unknown lifecycle storage alias.")


def valid_object_key(alias: str, key: str) -> bool:
    return (
        bool(key)
        and alias in ALLOWED_STORAGE
        and not key.startswith("/")
        and ".." not in key.split("/")
        and key.startswith(ALLOWED_STORAGE[alias])
    )


def object_key_digest(storage_alias: str, object_key: str) -> str:
    key = settings.SECRET_KEY.encode("utf-8")
    payload = f"nestfind-blob:{storage_alias}:{object_key}".encode("utf-8")
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _event(task, outcome: str, detail: str = "", *, object_key: str | None = None) -> None:
    key = object_key if object_key is not None else task.object_key
    BlobDeletionEvent.objects.create(
        task=task,
        storage_alias=task.storage_alias,
        object_key_digest=object_key_digest(task.storage_alias, key) if key else "",
        attempt=task.attempts,
        outcome=outcome,
        detail=detail[:500],
    )


def queue_blob_deletion(
    *,
    storage_alias: str,
    object_key: str,
    owner=None,
    reason: str,
    delay: timedelta | None = None,
) -> BlobDeletionTask | None:
    """Create one durable task. Invalid paths are never persisted or executed."""
    if not valid_object_key(storage_alias, object_key):
        return None
    now = timezone.now()
    defaults = {
        "owner_kind": owner._meta.label_lower if owner is not None else "",
        "owner_id": str(getattr(owner, "pk", "")),
        "reason": reason[:80],
        "next_attempt_at": now + (delay or timedelta()),
    }
    try:
        task, created = BlobDeletionTask.objects.get_or_create(
            storage_alias=storage_alias, object_key=object_key, defaults=defaults
        )
    except IntegrityError:
        task = BlobDeletionTask.objects.get(
            storage_alias=storage_alias, object_key=object_key
        )
        created = False
    if created:
        _event(task, "queued")
    return task


def queue_after_commit(**kwargs) -> None:
    transaction.on_commit(lambda: queue_and_attempt(**kwargs))


def queue_and_attempt(**kwargs) -> BlobDeletionTask | None:
    task = queue_blob_deletion(**kwargs)
    if (
        task
        and task.state == DeletionState.PENDING
        and task.next_attempt_at <= timezone.now()
    ):
        attempt_blob_deletion(task.pk)
    return task


def attempt_blob_deletion(task_id) -> bool:
    with transaction.atomic():
        task = BlobDeletionTask.objects.select_for_update().get(pk=task_id)
        if task.state != DeletionState.PENDING or task.next_attempt_at > timezone.now():
            return task.state == DeletionState.DELETED
        if not valid_object_key(task.storage_alias, task.object_key):
            task.state = DeletionState.DEAD_LETTER
            task.last_error = "Rejected non-allowlisted object key."
            task.save(update_fields=["state", "last_error"])
            _event(task, "dead_letter", task.last_error)
            return False
        task.attempts += 1
        object_key = task.object_key
        try:
            storage_for_alias(task.storage_alias).delete(object_key)
        except (
            Exception
        ) as exc:  # storage backends surface heterogeneous transient failures
            task.last_error = type(exc).__name__[:500]
            if task.attempts >= MAX_ATTEMPTS:
                task.state = DeletionState.DEAD_LETTER
                task.save(update_fields=["attempts", "last_error", "state"])
                _event(task, "dead_letter", task.last_error, object_key=object_key)
            else:
                task.next_attempt_at = timezone.now() + timedelta(
                    minutes=2 ** (task.attempts - 1)
                )
                task.save(update_fields=["attempts", "last_error", "next_attempt_at"])
                _event(task, "retry", task.last_error, object_key=object_key)
            return False
        _event(task, "deleted", object_key=object_key)
        # Successful work items must not retain full storage keys (NF-SEC-048).
        task.delete()
        return True


def retry_due_deletions(*, limit: int = 100) -> int:
    ids = list(
        BlobDeletionTask.objects.filter(
            state=DeletionState.PENDING, next_attempt_at__lte=timezone.now()
        )
        .order_by("next_attempt_at", "id")
        .values_list("id", flat=True)[:limit]
    )
    return sum(1 for task_id in ids if attempt_blob_deletion(task_id))


def alert_and_redact_dead_letters(*, now=None) -> dict:
    """Alert unresolved dead letters at 30 days; redact resolved ones."""
    now = now or timezone.now()
    alert_cutoff = now - timedelta(days=DEAD_LETTER_ALERT_DAYS)
    alerted = 0
    redacted = 0
    for task in BlobDeletionTask.objects.filter(
        state=DeletionState.DEAD_LETTER,
        created_at__lte=alert_cutoff,
        alerted_at__isnull=True,
    ).iterator():
        logger.warning(
            "lifecycle_dead_letter_unresolved task_id=%s storage=%s age_days=%s reason=%s",
            task.id,
            task.storage_alias,
            (now - task.created_at).days,
            task.reason,
        )
        task.alerted_at = now
        task.save(update_fields=["alerted_at"])
        alerted += 1

    for task in BlobDeletionTask.objects.filter(
        state=DeletionState.DEAD_LETTER
    ).iterator():
        if not task.object_key:
            continue
        try:
            exists = storage_for_alias(task.storage_alias).exists(task.object_key)
        except (OSError, ValueError, NotImplementedError):
            continue
        if exists:
            continue
        # Object is gone: resolution complete — redact identifying fields.
        _event(task, "redacted", "dead letter resolved; key cleared", object_key=task.object_key)
        task.object_key = ""
        task.owner_id = ""
        task.owner_kind = ""
        task.last_error = ""
        task.state = DeletionState.REDACTED
        task.redacted_at = now
        task.completed_at = now
        task.save(
            update_fields=[
                "object_key",
                "owner_id",
                "owner_kind",
                "last_error",
                "state",
                "redacted_at",
                "completed_at",
            ]
        )
        redacted += 1
    return {"alerted": alerted, "redacted": redacted}


def expire_orphan_inventories(*, now=None) -> int:
    now = now or timezone.now()
    applied_cutoff = now - timedelta(days=ORPHAN_APPLIED_RETENTION_DAYS)
    unresolved_cutoff = now - timedelta(days=ORPHAN_UNRESOLVED_RETENTION_DAYS)
    deleted, _ = MediaOrphanInventory.objects.filter(applied_at__lt=applied_cutoff).delete()
    deleted_unresolved, _ = MediaOrphanInventory.objects.filter(
        applied_at__isnull=True, created_at__lt=unresolved_cutoff
    ).delete()
    return deleted + deleted_unresolved


def user_is_held(user_id) -> bool:
    return LegalHold.objects.filter(
        user_id=user_id, expires_at__gt=timezone.now()
    ).exists()


def subject_digest(user_id) -> str:
    key = settings.SECRET_KEY.encode("utf-8")
    return hmac.new(
        key, f"nestfind-erasure:{user_id}".encode("utf-8"), hashlib.sha256
    ).hexdigest()


def _queue_field(
    owner, field_name: str, storage_alias: str, reason: str, *, delay=None
) -> None:
    field = getattr(owner, field_name)
    if field and field.name:
        queue_after_commit(
            storage_alias=storage_alias,
            object_key=field.name,
            owner=owner,
            reason=reason,
            delay=delay,
        )


def erase_account(user) -> AccountErasureRequest:
    """Irreversibly de-identify an authenticated account and remove owned content."""
    from apps.accounts.models import Role, User
    from apps.listings.models import Listing
    from apps.scouts.models import ChatMessage, ScoutBrief
    from apps.verification.models import VerificationApplication

    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        digest = subject_digest(user.pk)
        existing = (
            ErasureTombstone.objects.filter(subject_digest=digest)
            .select_related("erasure_request")
            .first()
        )
        if existing:
            return existing.erasure_request
        # A hold already revokes access and intentionally prevents the content purge.
        if user_is_held(user.pk):
            raise PermissionError("This account is subject to an active legal hold.")
        request = AccountErasureRequest.objects.create(
            user=user, completed_at=timezone.now()
        )
        for application in VerificationApplication.objects.select_for_update().filter(
            user=user
        ):
            for name in ("id_front", "id_back", "selfie", "approval_letter"):
                _queue_field(application, name, "private", "account_erasure")
                setattr(application, name, "")
            application.notes = ""
            application.reviewer_attestation = {}
            application.save(
                update_fields=[
                    "id_front",
                    "id_back",
                    "selfie",
                    "approval_letter",
                    "notes",
                    "reviewer_attestation",
                    "updated_at",
                ]
            )
        # Cascades invoke lifecycle signals for photos and chat attachments.
        Listing.objects.filter(poster=user).delete()
        ScoutBrief.objects.filter(client=user).delete()
        ChatMessage.objects.filter(quote_from=user.email).update(
            quote_body="", quote_from=""
        )
        # This also clears legacy quote fields by removing messages authored by
        # the erased account outside a client-owned brief (for example, scouts).
        ChatMessage.objects.filter(sender=user).delete()
        user.email = f"erased-{digest[:24]}@invalid.nestfind"
        user.phone = ""
        user.poster_type = None
        user.university = None
        user.role = Role.SEEKER
        user.is_active = False
        user.is_staff = False
        user.is_superuser = False
        user.is_verified_poster = False
        user.is_student_verified = False
        user.auth_version += 1
        user.set_password(make_password(None))
        user.save()
        ErasureTombstone.objects.create(
            subject_digest=digest,
            erasure_request=request,
            completed_at=request.completed_at,
        )
    return request


def export_tombstone_ledger() -> dict:
    tombstones = list(
        ErasureTombstone.objects.order_by("subject_digest").values(
            "subject_digest", "completed_at", "schema_version"
        )
    )
    payload = {
        "version": 1,
        "tombstones": [
            {**row, "completed_at": row["completed_at"].isoformat()}
            for row in tombstones
        ],
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    payload["signature"] = hmac.new(
        settings.SECRET_KEY.encode("utf-8"), encoded, hashlib.sha256
    ).hexdigest()
    return payload


def verify_tombstone_ledger(payload: dict) -> bool:
    signature = payload.get("signature", "")
    unsigned = {key: value for key, value in payload.items() if key != "signature"}
    encoded = json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    expected = hmac.new(
        settings.SECRET_KEY.encode("utf-8"), encoded, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(signature, expected)


def media_serving_enabled() -> bool:
    if not getattr(settings, "NESTFIND_RESTORE_MODE", False):
        return True
    from apps.lifecycle.models import RestoreGate

    # A gate restored along with an old database is insufficient: every restore
    # must use a fresh operator-provided id and complete reconciliation itself.
    run_id = getattr(settings, "NESTFIND_RESTORE_RUN_ID", "")
    return bool(run_id) and RestoreGate.objects.filter(restore_run_id=run_id).exists()
