from __future__ import annotations

import hashlib
import hmac
import json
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
)

MAX_ATTEMPTS = 5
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


def _event(task, outcome: str, detail: str = "") -> None:
    BlobDeletionEvent.objects.create(
        task=task,
        storage_alias=task.storage_alias,
        object_key=task.object_key,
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
        try:
            storage_for_alias(task.storage_alias).delete(task.object_key)
        except (
            Exception
        ) as exc:  # storage backends surface heterogeneous transient failures
            task.last_error = type(exc).__name__[:500]
            if task.attempts >= MAX_ATTEMPTS:
                task.state = DeletionState.DEAD_LETTER
                task.save(update_fields=["attempts", "last_error", "state"])
                _event(task, "dead_letter", task.last_error)
            else:
                task.next_attempt_at = timezone.now() + timedelta(
                    minutes=2 ** (task.attempts - 1)
                )
                task.save(update_fields=["attempts", "last_error", "next_attempt_at"])
                _event(task, "retry", task.last_error)
            return False
        task.state = DeletionState.DELETED
        task.completed_at = timezone.now()
        task.last_error = ""
        task.save(update_fields=["attempts", "state", "completed_at", "last_error"])
        _event(task, "deleted")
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
