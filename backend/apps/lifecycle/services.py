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


RETAINED_EVIDENCE_DAYS = 365 * 2  # ADR-017: same two-year audit retention.


SCOUT_REDACTION_LABEL = "[Removed: account erased]"
SCOUT_ASSIGNED_LITERAL = "Scout assigned."


def _participant_brief_ids(user) -> set:
    """Briefs the user took part in: as client, current scout or former scout."""
    from django.db.models import Q

    from apps.scouts.models import ScoutAuditEvent, ScoutBrief

    uid = str(user.id)
    ids = set(
        ScoutBrief.objects.filter(Q(client=user) | Q(assigned_scout=user)).values_list(
            "id", flat=True
        )
    )
    events = ScoutAuditEvent.objects.filter(
        action__in=("assign_scout", "reassign_scout")
    ).values_list("brief_id", "old_value", "new_value")
    for brief_id, old, new in events:
        if (old or {}).get("assigned_scout") == uid or (new or {}).get(
            "assigned_scout"
        ) == uid:
            ids.add(brief_id)
    return ids


def _email_token_pattern(email: str) -> str:
    """Whole-address regex: not embedded in a longer address (escaped input)."""
    import re

    boundary = r"[A-Za-z0-9._%+\-]"
    # A sentence-ending "." after the address still matches; "." followed by
    # another address character (a longer domain) does not.
    after = r"(?![A-Za-z0-9_%+\-]|\.[A-Za-z0-9_%+\-])"
    return rf"(?<!{boundary}){re.escape(email)}{after}"


# ADR-017 PR-9.74 (NF-SEC-078, option b): ScoutAuditEvent actions only staff can
# write. Their reasons are organisational evidence (ADR-016) and survive the
# author's erasure. The rule keys on the action, not on the actor's current role.
STAFF_ONLY_EVIDENCE_ACTIONS = (
    "assign_scout",
    "reassign_scout",
    "viewing_cancelled_on_reassign",
    "viewing_staff_override_completed",
    "service_fee_quote",
    "service_fee_paid",
    "service_fee_paid_reversed",
    "lease_confirmed",
    "lease_reversed",
    "commission_amount_set",
    "commission_amount_cleared",
    "commission_paid",
    "commission_paid_reversed",
)


def _redact_scout_authored_text(user, email: str) -> None:
    """ADR-017 section 2 (PR-9.72 / NF-SEC-076, scoped by PR-9.73 / NF-SEC-077).

    Stage, timestamps, viewing status and finance gates stay as pseudonymised
    evidence. Text written by the erased user is replaced everywhere; text that
    merely names them is replaced only on briefs they took part in, matching the
    whole address. Text others wrote on other briefs is kept as written.
    """
    import re

    from django.db.models import Q

    from apps.scouts.models import ScoutAuditEvent, ScoutStageLog, ViewingRecord

    participant = _participant_brief_ids(user)
    ScoutStageLog.objects.filter(updated_by=user).update(notes=SCOUT_REDACTION_LABEL)
    email = (email or "").strip()
    pattern = re.compile(_email_token_pattern(email), re.IGNORECASE) if email else None
    named_logs, named_events = [], []
    if pattern and participant:
        named_logs = [
            (pk, notes)
            for pk, notes in ScoutStageLog.objects.filter(
                brief_id__in=participant, notes__icontains=email
            ).values_list("pk", "notes")
            if pattern.search(notes)
        ]
        named_events = [
            pk
            for pk, reason in ScoutAuditEvent.objects.filter(
                brief_id__in=participant, reason__icontains=email
            ).values_list("pk", "reason")
            if pattern.search(reason)
        ]
    for pk, notes in named_logs:
        label = (
            SCOUT_ASSIGNED_LITERAL
            if notes.lower().startswith("scout assigned")
            else SCOUT_REDACTION_LABEL
        )
        ScoutStageLog.objects.filter(pk=pk).update(notes=label)
    audit = (Q(actor=user) & ~Q(action__in=STAFF_ONLY_EVIDENCE_ACTIONS)) | Q(
        pk__in=named_events
    )
    # ScoutAuditEvent.save()/delete() are immutable by design; this privileged
    # erasure path (ADR-017, same pattern as the PR-9.43 purge job) uses a
    # queryset update and keeps action, values, timestamps and actor.
    ScoutAuditEvent.objects.filter(audit).exclude(reason="").update(
        reason=SCOUT_REDACTION_LABEL
    )
    ViewingRecord.objects.filter(attended_by=user).exclude(evidence_note="").update(
        evidence_note=SCOUT_REDACTION_LABEL
    )


def _retain_evidence_pseudonymised(user, digest: str) -> None:
    """ADR-017: keep reports, moderation, viewing and finance evidence.

    Rows other people or staff depend on stay, tied to the tombstone digest.
    Only the erased user's own free text, contact data and media are removed.
    """
    from apps.listings.models import Listing, ListingPhoto, ListingStatus, Report
    from apps.scouts.models import ChatThread, ScoutBrief

    _redact_scout_authored_text(user, user.email)
    for listing in Listing.objects.select_for_update().filter(poster=user):
        # Per-instance deletes fire the lifecycle signals that queue blob removal.
        for photo in ListingPhoto.objects.filter(listing=listing):
            photo.delete()
    Listing.objects.filter(poster=user).update(
        poster_tombstone_digest=digest,
        status=ListingStatus.ARCHIVED,
        title="",
        description="",
        location_text="",
        lat=None,
        lng=None,
        caretaker_name="",
        caretaker_phone="",
        utilities={},
        edit_snapshot=None,
        viewing_scheduled_at=None,
    )
    Report.objects.filter(reporter=user).update(
        reporter=None, reporter_tombstone_digest=digest, details=""
    )
    # Chat is client/scout conversation, not evidence: remove it (and attachments).
    ChatThread.objects.filter(brief__client=user).delete()
    ScoutBrief.objects.filter(client=user).update(
        client_tombstone_digest=digest,
        preferred_areas="",
        must_haves={},
        move_in_date=None,
        guardian_safe_note="",
        share_token_prefix="",
        share_token_hash="",
        share_created_at=None,
        share_expires_at=None,
    )


def record_blocked_erasure(user) -> None:
    """Staff queue item for an erasure that could not complete (409 path)."""
    AccountErasureRequest.objects.get_or_create(
        user_id=user.pk, outcome="blocked", completed_at=None
    )


def expire_retained_evidence(*, now=None) -> int:
    """Purge ADR-017 retained evidence two years after the subject's erasure."""
    from apps.listings.models import (
        Listing,
        ListingModerationEvent,
        Report,
        ReportEnforcementEvent,
    )
    from apps.scouts.models import (
        ScoutAuditEvent,
        ScoutBrief,
        ScoutStageLog,
        ViewingRecord,
    )

    now = now or timezone.now()
    digests = list(
        ErasureTombstone.objects.filter(
            completed_at__lt=now - timedelta(days=RETAINED_EVIDENCE_DAYS)
        ).values_list("subject_digest", flat=True)
    )
    if not digests:
        return 0
    purged = 0
    with transaction.atomic():
        # Querysets bypass the immutable model-level delete() on purpose: this
        # privileged job is the only expiry path for retained evidence.
        briefs = ScoutBrief.objects.filter(client_tombstone_digest__in=digests)
        brief_ids = list(briefs.values_list("pk", flat=True))
        purged += ScoutAuditEvent.objects.filter(brief_id__in=brief_ids).delete()[0]
        purged += ViewingRecord.objects.filter(brief_id__in=brief_ids).delete()[0]
        purged += ScoutStageLog.objects.filter(brief_id__in=brief_ids).delete()[0]
        purged += ScoutBrief.objects.filter(pk__in=brief_ids).delete()[0]
        reports = Report.objects.filter(
            reporter_tombstone_digest__in=digests
        ) | Report.objects.filter(listing__poster_tombstone_digest__in=digests)
        report_ids = list(reports.values_list("pk", flat=True))
        purged += ReportEnforcementEvent.objects.filter(
            report_id__in=report_ids
        ).delete()[0]
        purged += Report.objects.filter(pk__in=report_ids).delete()[0]
        # A shell still referenced by another client's viewing stays until that
        # brief's own retention ends.
        shells = Listing.objects.filter(
            poster_tombstone_digest__in=digests, viewingrecord__isnull=True
        )
        shell_ids = list(shells.values_list("pk", flat=True))
        purged += ListingModerationEvent.objects.filter(
            listing_id__in=shell_ids
        ).delete()[0]
        purged += Listing.objects.filter(pk__in=shell_ids).delete()[0]
    return purged


def erase_account(user) -> AccountErasureRequest:
    """Irreversibly de-identify an authenticated account and remove owned content."""
    from apps.accounts.models import Role, User
    from apps.scouts.models import ChatMessage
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
        _retain_evidence_pseudonymised(user, digest)
        # PR-9.75 / ADR-004: an erased scout keeps no scout-party grant row (also on replay).
        from apps.listings.services import revoke_scout_held_grants

        revoke_scout_held_grants(
            scout_id=user.pk, revoked_by=None, reason="System: scout account erased."
        )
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
