import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role
from apps.listings.models import Listing, ListingStatus
from apps.scouts.emails import (
    send_brief_submitted_email,
    send_scout_assigned_email,
    send_stage_advanced_email,
)
from apps.scouts.models import (
    GUARDIAN_UPDATE_COPY,
    STAGE_ORDER,
    GuardianUpdateCode,
    ScoutAuditEvent,
    ScoutBrief,
    ScoutStage,
    ScoutStageLog,
    ViewingRecord,
    ViewingStatus,
)

_UNSET = object()

# ADR-008: parent/guardian share links expire after 30 days.
SHARE_EXPIRY_DAYS = 30

# Boolean must-haves safe to show on the public guardian share projection.
PUBLIC_MUST_HAVE_KEYS = ("wifi", "furnished", "parking")


def sanitize_public_must_haves(must_haves) -> dict:
    """Keep only client-facing boolean flags; drop listing ids and mode."""
    if not isinstance(must_haves, dict):
        return {}
    return {key: True for key in PUBLIC_MUST_HAVE_KEYS if must_haves.get(key) is True}


def linked_listing_payload(must_haves, request=None) -> dict | None:
    """Resolve cover + title from must_haves.listing_id for a published listing."""
    if not isinstance(must_haves, dict):
        return None
    raw_id = must_haves.get("listing_id")
    if not raw_id:
        return None
    try:
        listing_uuid = uuid.UUID(str(raw_id))
    except (TypeError, ValueError):
        return None
    listing = (
        Listing.objects.filter(pk=listing_uuid, status=ListingStatus.PUBLISHED)
        .prefetch_related("photos")
        .first()
    )
    if listing is None:
        return None
    title = must_haves.get("listing_title")
    if not isinstance(title, str) or not title.strip():
        title = listing.title
    else:
        title = title.strip()
    cover_url = None
    photo = (
        listing.photos.filter(published_image__gt="")
        .order_by("sort_order", "uploaded_at")
        .first()
    )
    if photo is not None:
        # Public guardian shares may show only the same approved derivative as
        # public browse. Keep it same-origin for the Next BFF media route.
        cover_url = reverse(
            "public-listing-photo",
            kwargs={"listing_id": listing.id, "photo_id": photo.id},
        )
    return {"title": title, "cover_url": cover_url}


def capability_digest(token: str) -> str:
    """Keyed digest for a 256-bit random capability. Not an adaptive password hash."""
    key = settings.SECRET_KEY.encode("utf-8")
    digest = hmac.new(key, token.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"hmac-sha256${digest}"


def _legacy_password_hash(stored: str) -> bool:
    return bool(stored) and not stored.startswith("hmac-sha256$")


def create_or_rotate_share(brief: ScoutBrief) -> ScoutBrief:
    """Issue a new unguessable share token (rotates any existing one)."""
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    brief.share_token_prefix = token[:16]
    brief.share_token_hash = capability_digest(token)
    brief.share_created_at = now
    brief.share_expires_at = now + timedelta(days=SHARE_EXPIRY_DAYS)
    brief.save(
        update_fields=[
            "share_token_prefix",
            "share_token_hash",
            "share_created_at",
            "share_expires_at",
            "updated_at",
        ]
    )
    # Return the short-lived raw capability only to its authenticated owner.
    brief._issued_share_token = token
    return brief


def revoke_share(brief: ScoutBrief) -> ScoutBrief:
    brief.share_token_prefix = ""
    brief.share_token_hash = ""
    brief.share_created_at = None
    brief.share_expires_at = None
    brief.save(
        update_fields=[
            "share_token_prefix",
            "share_token_hash",
            "share_created_at",
            "share_expires_at",
            "updated_at",
        ]
    )
    return brief


def share_is_active(brief: ScoutBrief) -> bool:
    if not brief.share_token_hash or not brief.share_expires_at:
        return False
    return brief.share_expires_at > timezone.now()


def share_public_url(token: str) -> str:
    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip("/")
    return f"{frontend}/brief-share/{token}"


def get_active_brief_by_share_token(token: str) -> ScoutBrief | None:
    # The stored prefix narrows a password-hash check; it is deliberately not a
    # unique credential.  Iterate to remain correct even if two capabilities
    # share the same prefix (and avoid treating that unlikely collision as an
    # application error).
    candidates = (
        ScoutBrief.objects.select_related("assigned_scout")
        .prefetch_related("stage_logs")
        .filter(share_token_prefix=token[:16])
    )
    for brief in candidates:
        if not share_is_active(brief):
            continue
        stored = brief.share_token_hash
        if stored.startswith("hmac-sha256$"):
            if hmac.compare_digest(stored, capability_digest(token)):
                return brief
            continue
        if _legacy_password_hash(stored) and check_password(token, stored):
            brief.share_token_hash = capability_digest(token)
            brief.save(update_fields=["share_token_hash", "updated_at"])
            return brief
    return None


def _stage_index(stage: str) -> int:
    try:
        return STAGE_ORDER.index(stage)
    except ValueError as exc:
        raise ValueError(f"Unknown stage: {stage}") from exc


def _has_substantive_scouting_note(brief: ScoutBrief) -> bool:
    for log in brief.stage_logs.filter(stage=ScoutStage.SCOUTING):
        text = (log.notes or "").strip()
        if not text:
            continue
        # New literal, legacy "Scout assigned: <email>" rows and the PR-9.72
        # erasure redaction label never count as the scout's own note.
        if text.startswith("Scout assigned") or text == "[Removed: account erased]":
            continue
        return True
    return False


def create_brief(*, client, validated_data: dict) -> ScoutBrief:
    brief = ScoutBrief.objects.create(client=client, **validated_data)
    ScoutStageLog.objects.create(
        brief=brief,
        stage=ScoutStage.BRIEF,
        notes="Housing brief submitted.",
        updated_by=client,
    )
    send_brief_submitted_email(brief)
    return brief


def _cancel_future_scheduled_viewings(brief: ScoutBrief, *, actor) -> int:
    """Cancel open future schedules; attended/completed rows stay immutable."""
    now = timezone.now()
    cancelled = 0
    for viewing in ViewingRecord.objects.select_for_update().filter(
        brief=brief,
        status=ViewingStatus.SCHEDULED,
        scheduled_for__gt=now,
    ):
        viewing.status = ViewingStatus.CANCELLED
        viewing.save(update_fields=["status"])
        ScoutAuditEvent.objects.create(
            brief=brief,
            actor=actor,
            action="viewing_cancelled_on_reassign",
            new_value={"viewing": str(viewing.id)},
        )
        cancelled += 1
    return cancelled


@transaction.atomic
def assign_scout(brief: ScoutBrief, *, scout, assigned_by) -> ScoutBrief:
    # Always decide from a locked row.  Admin requests can race across workers.
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    if getattr(scout, "role", None) != Role.SCOUT or not scout.is_active:
        raise ValueError("Assigned user must have the scout role.")
    if brief.assigned_scout_id is None and brief.current_stage != ScoutStage.BRIEF:
        raise ValueError("Only briefs in the brief stage can be assigned.")
    if brief.assigned_scout_id == scout.id:
        return brief

    old = str(brief.assigned_scout_id or "")
    was_reassign = brief.assigned_scout_id is not None
    if was_reassign:
        _cancel_future_scheduled_viewings(brief, actor=assigned_by)
        # PR-9.75 / ADR-004: de-designation ends the old scout's scout-party grant rows
        # unless that scout still serves another brief of the same client.
        from apps.listings.services import revoke_scout_held_grants

        if not ScoutBrief.objects.filter(
            client_id=brief.client_id, assigned_scout_id=brief.assigned_scout_id
        ).exclude(pk=brief.pk).exists():
            revoke_scout_held_grants(
                scout_id=brief.assigned_scout_id,
                seeker_id=brief.client_id,
                revoked_by=assigned_by,
                reason="System: scout reassigned.",
            )

    brief.assigned_scout = scout
    # PR-9.60: stamp the assignment time so list_messages can cap the scout's view.
    brief.scout_assigned_at = timezone.now()
    if brief.current_stage == ScoutStage.BRIEF:
        brief.current_stage = ScoutStage.SCOUTING
        brief.save(
            update_fields=["assigned_scout", "scout_assigned_at", "current_stage", "updated_at"]
        )
        ScoutStageLog.objects.create(
            brief=brief,
            stage=ScoutStage.SCOUTING,
            notes="Scout assigned.",
            updated_by=assigned_by,
        )
        transaction.on_commit(lambda: send_scout_assigned_email(brief))
        transaction.on_commit(
            lambda: send_stage_advanced_email(
                brief, notes=f"Scout {scout.email} has been assigned."
            )
        )
    else:
        brief.save(update_fields=["assigned_scout", "scout_assigned_at", "updated_at"])
        transaction.on_commit(lambda: send_scout_assigned_email(brief))
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=assigned_by,
        action="reassign_scout" if was_reassign else "assign_scout",
        old_value={"assigned_scout": old},
        new_value={"assigned_scout": str(scout.id)},
    )
    return brief


@transaction.atomic
def render_guardian_update(code: str) -> str:
    """Return fixed public copy for a guardian update code (no caller text)."""
    try:
        enum_code = GuardianUpdateCode(code)
    except ValueError as exc:
        raise ValueError("Unsupported guardian update code.") from exc
    return GUARDIAN_UPDATE_COPY[enum_code]


@transaction.atomic
def update_brief_stage(
    brief: ScoutBrief,
    *,
    stage: str,
    notes: str,
    updated_by,
    guardian_update=_UNSET,
) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    if brief.assigned_scout_id is None:
        raise ValueError("Brief has no assigned scout.")
    if brief.assigned_scout_id != updated_by.id and not getattr(
        updated_by, "is_staff", False
    ):
        raise ValueError("Only the assigned scout can update this brief.")

    current_idx = _stage_index(brief.current_stage)
    target_idx = _stage_index(stage)

    if target_idx < current_idx:
        raise ValueError("Cannot move a brief backward.")
    if target_idx > current_idx + 1:
        raise ValueError("Skipping stages requires an admin override (not in v1).")

    # Leaving viewings requires at least one completed accompanied viewing.
    if (
        brief.current_stage == ScoutStage.VIEWINGS
        and target_idx > current_idx
        and not ViewingRecord.objects.filter(
            brief=brief, status=ViewingStatus.COMPLETED
        ).exists()
    ):
        raise ValueError(
            "Complete at least one accompanied viewing before leaving the viewings stage."
        )

    if stage == ScoutStage.VIEWINGS and brief.current_stage == ScoutStage.SCOUTING:
        if not _has_substantive_scouting_note(brief):
            # Allow this request's notes to satisfy the requirement first.
            if not (notes or "").strip():
                raise ValueError(
                    "Add at least one scouting note before advancing to viewings."
                )
            ScoutStageLog.objects.create(
                brief=brief,
                stage=ScoutStage.SCOUTING,
                notes=notes.strip(),
                updated_by=updated_by,
            )

    def _apply_guardian_update(code: str) -> None:
        render_guardian_update(code)  # validate before write
        old_code = brief.guardian_update_code
        brief.guardian_update_code = code
        # Legacy free-text must never re-enter the public projection.
        brief.guardian_safe_note = ""
        ScoutAuditEvent.objects.create(
            brief=brief,
            actor=updated_by,
            action="guardian_update",
            old_value={"code": old_code or ""},
            new_value={"code": code},
        )

    if target_idx == current_idx:
        if not (notes or "").strip() and guardian_update is _UNSET:
            raise ValueError(
                "Provide notes or a guardian update when updating the same stage."
            )
        update_fields = ["updated_at"]
        if (notes or "").strip():
            ScoutStageLog.objects.create(
                brief=brief,
                stage=stage,
                notes=notes.strip(),
                updated_by=updated_by,
            )
        if guardian_update is not _UNSET:
            _apply_guardian_update(guardian_update)
            update_fields.extend(["guardian_update_code", "guardian_safe_note"])
        brief.save(update_fields=update_fields)
        return brief

    brief.current_stage = stage
    update_fields = ["current_stage", "updated_at"]
    brief.save(update_fields=update_fields)

    # When we already logged scouting notes above to satisfy the gate, still
    # record the stage advance (notes may repeat — acceptable for v1).
    ScoutStageLog.objects.create(
        brief=brief,
        stage=stage,
        notes=(notes or "").strip(),
        updated_by=updated_by,
    )
    transaction.on_commit(lambda: send_stage_advanced_email(brief, notes=notes or ""))
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=updated_by,
        action="stage",
        old_value={"stage": STAGE_ORDER[current_idx]},
        new_value={"stage": stage},
        reason=(notes or "").strip(),
    )
    if guardian_update is not _UNSET:
        _apply_guardian_update(guardian_update)
        brief.save(
            update_fields=["guardian_update_code", "guardian_safe_note", "updated_at"]
        )
    return brief


def _require_assigned_scout_or_staff(*, brief, actor) -> None:
    if actor != brief.assigned_scout and not getattr(actor, "is_staff", False):
        raise ValueError("Only the assigned scout can update this viewing.")


@transaction.atomic
def schedule_viewing(
    *, brief, actor, listing_id, scheduled_for
) -> ViewingRecord:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    _require_assigned_scout_or_staff(brief=brief, actor=actor)
    if brief.current_stage != ScoutStage.VIEWINGS:
        raise ValueError("Viewings can only be scheduled in the viewings stage.")
    try:
        listing = Listing.objects.select_for_update().get(pk=listing_id)
    except Listing.DoesNotExist as exc:
        raise ValueError("Listing not found.") from exc
    if listing.status != ListingStatus.PUBLISHED:
        raise ValueError("Only published listings can be scheduled for a viewing.")
    if scheduled_for is None:
        raise ValueError("scheduled_for is required.")
    viewing = ViewingRecord.objects.create(
        brief=brief,
        listing=listing,
        status=ViewingStatus.SCHEDULED,
        scheduled_for=scheduled_for,
    )
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="viewing_scheduled",
        new_value={
            "viewing": str(viewing.id),
            "listing": str(listing.id),
            "scheduled_for": scheduled_for.isoformat(),
        },
    )
    return viewing


@transaction.atomic
def record_viewing_attendance(
    *, viewing, actor, evidence_note: str
) -> ViewingRecord:
    viewing = (
        ViewingRecord.objects.select_for_update()
        .select_related("brief")
        .get(pk=viewing.pk)
    )
    brief = ScoutBrief.objects.select_for_update().get(pk=viewing.brief_id)
    _require_assigned_scout_or_staff(brief=brief, actor=actor)
    if viewing.status != ViewingStatus.SCHEDULED:
        raise ValueError("Only a scheduled viewing can be marked attended.")
    note = (evidence_note or "").strip()
    if len(note) < 10:
        raise ValueError("Attendance evidence must be at least 10 characters.")
    now = timezone.now()
    viewing.status = ViewingStatus.ATTENDED
    viewing.attended_at = now
    viewing.attended_by = actor
    viewing.evidence_note = note
    viewing.save(
        update_fields=[
            "status",
            "attended_at",
            "attended_by",
            "evidence_note",
        ]
    )
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="viewing_attended",
        new_value={"viewing": str(viewing.id)},
    )
    return viewing


@transaction.atomic
def confirm_viewing(*, viewing, client) -> ViewingRecord:
    viewing = (
        ViewingRecord.objects.select_for_update()
        .select_related("brief")
        .get(pk=viewing.pk)
    )
    ScoutBrief.objects.select_for_update().get(pk=viewing.brief_id)
    if viewing.brief.client_id != client.id:
        raise ValueError("Viewing cannot be confirmed.")
    if viewing.status != ViewingStatus.ATTENDED:
        raise ValueError("Only an attended viewing can be confirmed by the seeker.")
    if viewing.client_confirmed_at is None:
        now = timezone.now()
        viewing.status = ViewingStatus.COMPLETED
        viewing.client_confirmed_at = now
        viewing.client_confirmed_by = client
        viewing.completed_at = now
        viewing.completed_by = client
        viewing.save(
            update_fields=[
                "status",
                "client_confirmed_at",
                "client_confirmed_by",
                "completed_at",
                "completed_by",
            ]
        )
        ScoutAuditEvent.objects.create(
            brief=viewing.brief,
            actor=client,
            action="viewing_client_confirmed",
            new_value={"viewing": str(viewing.id)},
        )
    return viewing


@transaction.atomic
def staff_override_complete_viewing(
    *, viewing, actor, reason: str
) -> ViewingRecord:
    if not getattr(actor, "is_staff", False):
        raise ValueError("Only an administrator can override viewing completion.")
    reason_value = (reason or "").strip()
    if len(reason_value) < 20:
        raise ValueError(
            "Staff completion override requires a reason of at least 20 characters."
        )
    viewing = (
        ViewingRecord.objects.select_for_update()
        .select_related("brief")
        .get(pk=viewing.pk)
    )
    ScoutBrief.objects.select_for_update().get(pk=viewing.brief_id)
    if viewing.status != ViewingStatus.ATTENDED:
        raise ValueError("Staff override is allowed only after attendance.")
    if viewing.status == ViewingStatus.COMPLETED:
        return viewing
    now = timezone.now()
    viewing.status = ViewingStatus.COMPLETED
    viewing.staff_override_at = now
    viewing.staff_override_by = actor
    viewing.staff_override_reason = reason_value
    viewing.completed_at = now
    viewing.completed_by = actor
    viewing.save(
        update_fields=[
            "status",
            "staff_override_at",
            "staff_override_by",
            "staff_override_reason",
            "completed_at",
            "completed_by",
        ]
    )
    ScoutAuditEvent.objects.create(
        brief=viewing.brief,
        actor=actor,
        action="viewing_staff_override_completed",
        new_value={"viewing": str(viewing.id)},
        reason=reason_value,
    )
    return viewing


def _require_admin_reason(*, actor, reason: str, minimum: int = 10) -> str:
    if not getattr(actor, "is_staff", False):
        raise ValueError("Only an administrator can update financial records.")
    value = (reason or "").strip()
    if len(value) < minimum:
        raise ValueError(
            f"A detailed reason of at least {minimum} characters is required."
        )
    return value


def _require_completed_viewing(brief: ScoutBrief) -> None:
    if not ViewingRecord.objects.filter(
        brief=brief, status=ViewingStatus.COMPLETED
    ).exists():
        raise ValueError(
            "A completed accompanied viewing is required before this finance action."
        )


@transaction.atomic
def quote_service_fee(
    brief: ScoutBrief, *, amount: int, actor, reason: str
) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if amount is None or int(amount) < 0:
        raise ValueError("Service fee quote must be a non-negative amount.")
    old = brief.service_fee_quoted_ksh
    brief.service_fee_quoted_ksh = int(amount)
    brief.save(update_fields=["service_fee_quoted_ksh", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="service_fee_quote",
        old_value={"amount": old},
        new_value={"amount": brief.service_fee_quoted_ksh},
        reason=reason,
    )
    return brief


@transaction.atomic
def mark_service_fee_paid(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    _require_completed_viewing(brief)
    if brief.service_fee_paid:
        return brief
    brief.service_fee_paid = True
    brief.save(update_fields=["service_fee_paid", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="service_fee_paid",
        old_value={"paid": False},
        new_value={"paid": True},
        reason=reason,
    )
    return brief


@transaction.atomic
def reverse_service_fee_paid(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if not brief.service_fee_paid:
        return brief
    brief.service_fee_paid = False
    brief.save(update_fields=["service_fee_paid", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="service_fee_paid_reversed",
        old_value={"paid": True},
        new_value={"paid": False},
        reason=reason,
    )
    return brief


@transaction.atomic
def confirm_lease(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if brief.lease_confirmed:
        return brief
    brief.lease_confirmed = True
    brief.save(update_fields=["lease_confirmed", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="lease_confirmed",
        old_value={"confirmed": False},
        new_value={"confirmed": True},
        reason=reason,
    )
    return brief


@transaction.atomic
def reverse_lease(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if brief.commission_paid:
        raise ValueError(
            "Reverse or clear commission payment before reversing the lease."
        )
    if brief.commission_amount_ksh is not None:
        raise ValueError(
            "Clear the commission amount before reversing the lease."
        )
    if not brief.lease_confirmed:
        return brief
    brief.lease_confirmed = False
    brief.save(update_fields=["lease_confirmed", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="lease_reversed",
        old_value={"confirmed": True},
        new_value={"confirmed": False},
        reason=reason,
    )
    return brief


@transaction.atomic
def set_commission_amount(
    brief: ScoutBrief, *, amount: int, actor, reason: str
) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if not brief.lease_confirmed:
        raise ValueError("Confirm the lease before recording a commission amount.")
    if amount is None or int(amount) <= 0:
        raise ValueError("Commission amount must be a positive integer.")
    if brief.commission_paid:
        raise ValueError("Reverse commission payment before changing the amount.")
    old = brief.commission_amount_ksh
    brief.commission_amount_ksh = int(amount)
    brief.save(update_fields=["commission_amount_ksh", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="commission_amount_set",
        old_value={"amount": old},
        new_value={"amount": brief.commission_amount_ksh},
        reason=reason,
    )
    return brief


@transaction.atomic
def clear_commission_amount(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if brief.commission_paid:
        raise ValueError("Reverse commission payment before clearing the amount.")
    old = brief.commission_amount_ksh
    if old is None:
        return brief
    brief.commission_amount_ksh = None
    brief.save(update_fields=["commission_amount_ksh", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="commission_amount_cleared",
        old_value={"amount": old},
        new_value={"amount": None},
        reason=reason,
    )
    return brief


@transaction.atomic
def mark_commission_paid(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if not brief.lease_confirmed:
        raise ValueError("Confirm the lease before recording commission payment.")
    if brief.commission_amount_ksh is None or brief.commission_amount_ksh <= 0:
        raise ValueError("Record a positive commission amount before payment.")
    if brief.commission_paid:
        return brief
    brief.commission_paid = True
    brief.save(update_fields=["commission_paid", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="commission_paid",
        old_value={"paid": False},
        new_value={"paid": True, "amount": brief.commission_amount_ksh},
        reason=reason,
    )
    return brief


@transaction.atomic
def reverse_commission_paid(brief: ScoutBrief, *, actor, reason: str) -> ScoutBrief:
    brief = ScoutBrief.objects.select_for_update().get(pk=brief.pk)
    reason = _require_admin_reason(actor=actor, reason=reason)
    if not brief.commission_paid:
        return brief
    brief.commission_paid = False
    brief.save(update_fields=["commission_paid", "updated_at"])
    ScoutAuditEvent.objects.create(
        brief=brief,
        actor=actor,
        action="commission_paid_reversed",
        old_value={"paid": True},
        new_value={"paid": False},
        reason=reason,
    )
    return brief


