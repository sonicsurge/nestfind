import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role
from apps.listings.models import Listing, ListingStatus
from apps.scouts.emails import (
    send_brief_submitted_email,
    send_scout_assigned_email,
    send_stage_advanced_email,
)
from apps.scouts.models import STAGE_ORDER, ScoutBrief, ScoutStage, ScoutStageLog

# ADR-008: parent/guardian share links expire after 30 days.
SHARE_EXPIRY_DAYS = 30

# Boolean must-haves safe to show on the public guardian share projection.
PUBLIC_MUST_HAVE_KEYS = ("wifi", "furnished", "parking")


def sanitize_public_must_haves(must_haves) -> dict:
    """Keep only client-facing boolean flags; drop listing ids and mode."""
    if not isinstance(must_haves, dict):
        return {}
    return {
        key: True
        for key in PUBLIC_MUST_HAVE_KEYS
        if must_haves.get(key) is True
    }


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


def create_or_rotate_share(brief: ScoutBrief) -> ScoutBrief:
    """Issue a new unguessable share token (rotates any existing one)."""
    token = secrets.token_urlsafe(32)
    now = timezone.now()
    brief.share_token = token
    brief.share_created_at = now
    brief.share_expires_at = now + timedelta(days=SHARE_EXPIRY_DAYS)
    brief.save(
        update_fields=[
            "share_token",
            "share_created_at",
            "share_expires_at",
            "updated_at",
        ]
    )
    return brief


def revoke_share(brief: ScoutBrief) -> ScoutBrief:
    brief.share_token = None
    brief.share_created_at = None
    brief.share_expires_at = None
    brief.save(
        update_fields=[
            "share_token",
            "share_created_at",
            "share_expires_at",
            "updated_at",
        ]
    )
    return brief


def share_is_active(brief: ScoutBrief) -> bool:
    if not brief.share_token or not brief.share_expires_at:
        return False
    return brief.share_expires_at > timezone.now()


def share_public_url(token: str) -> str:
    frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000").rstrip("/")
    return f"{frontend}/brief-share/{token}"


def get_active_brief_by_share_token(token: str) -> ScoutBrief | None:
    try:
        brief = (
            ScoutBrief.objects.select_related("assigned_scout")
            .prefetch_related("stage_logs")
            .get(share_token=token)
        )
    except ScoutBrief.DoesNotExist:
        return None
    if not share_is_active(brief):
        return None
    return brief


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
        if text.startswith("Scout assigned:"):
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


def assign_scout(brief: ScoutBrief, *, scout, assigned_by) -> ScoutBrief:
    if brief.assigned_scout_id and brief.assigned_scout_id != scout.id:
        raise ValueError("Brief already has an assigned scout.")
    if getattr(scout, "role", None) != Role.SCOUT:
        raise ValueError("Assigned user must have the scout role.")
    if brief.current_stage != ScoutStage.BRIEF and not brief.assigned_scout_id:
        raise ValueError("Only briefs in the brief stage can be assigned.")
    if brief.current_stage not in (ScoutStage.BRIEF, ScoutStage.SCOUTING):
        raise ValueError("Cannot reassign after scouting has progressed.")

    brief.assigned_scout = scout
    if brief.current_stage == ScoutStage.BRIEF:
        brief.current_stage = ScoutStage.SCOUTING
        brief.save(update_fields=["assigned_scout", "current_stage", "updated_at"])
        ScoutStageLog.objects.create(
            brief=brief,
            stage=ScoutStage.SCOUTING,
            notes=f"Scout assigned: {scout.email}",
            updated_by=assigned_by,
        )
        send_scout_assigned_email(brief)
        send_stage_advanced_email(
            brief, notes=f"Scout {scout.email} has been assigned."
        )
    else:
        brief.save(update_fields=["assigned_scout", "updated_at"])
        send_scout_assigned_email(brief)
    return brief


def update_brief_stage(
    brief: ScoutBrief,
    *,
    stage: str,
    notes: str,
    updated_by,
    service_fee_paid: bool | None = None,
) -> ScoutBrief:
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

    if (
        stage == ScoutStage.VIEWINGS
        and brief.current_stage == ScoutStage.SCOUTING
    ):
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

    effective_stage = stage
    if service_fee_paid is True:
        if _stage_index(effective_stage) < _stage_index(ScoutStage.VIEWINGS):
            raise ValueError(
                "Service fee cannot be marked paid before the viewings stage."
            )
        brief.service_fee_paid = True

    if target_idx == current_idx:
        if not (notes or "").strip() and service_fee_paid is None:
            raise ValueError("Provide notes when updating the same stage.")
        update_fields = ["updated_at"]
        if service_fee_paid is True:
            update_fields.append("service_fee_paid")
        if (notes or "").strip():
            ScoutStageLog.objects.create(
                brief=brief,
                stage=stage,
                notes=notes.strip(),
                updated_by=updated_by,
            )
        brief.save(update_fields=update_fields)
        return brief

    brief.current_stage = stage
    update_fields = ["current_stage", "updated_at"]
    if service_fee_paid is True:
        update_fields.append("service_fee_paid")
    brief.save(update_fields=update_fields)

    # When we already logged scouting notes above to satisfy the gate, still
    # record the stage advance (notes may repeat — acceptable for v1).
    ScoutStageLog.objects.create(
        brief=brief,
        stage=stage,
        notes=(notes or "").strip(),
        updated_by=updated_by,
    )
    send_stage_advanced_email(brief, notes=notes or "")
    return brief


def set_service_fee_paid(brief: ScoutBrief, *, paid: bool) -> ScoutBrief:
    if paid and not brief.payment_allowed:
        raise ValueError(
            "Service fee cannot be marked paid before the viewings stage."
        )
    brief.service_fee_paid = paid
    brief.save(update_fields=["service_fee_paid", "updated_at"])
    return brief


def set_lease_confirmed(brief: ScoutBrief, *, confirmed: bool) -> ScoutBrief:
    brief.lease_confirmed = confirmed
    brief.save(update_fields=["lease_confirmed", "updated_at"])
    return brief
