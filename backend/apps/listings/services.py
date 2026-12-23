import hashlib
import math
import re
import uuid
from datetime import timedelta
from decimal import ROUND_FLOOR, Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.accounts.models import Role, User
from apps.content.models import UtilityOption
from apps.core.media import MediaValidationError
from apps.core.reservations import ensure_listing_quota
from apps.listings.models import (
    PUBLIC_PROPERTY_TYPE_STATUSES,
    GrantParty,
    Listing,
    ListingDisclosureAccessEvent,
    ListingDisclosureGrant,
    ListingModerationAction,
    ListingModerationEvent,
    ListingPhoto,
    ListingStatus,
    ListingVisibility,
    ModerationHoldSource,
    PropertyType,
    PropertyTypeStatus,
    Report,
    ReportEnforcementEvent,
    ReportStatus,
    VerificationBadge,
    normalize_property_type_name,
)
from apps.universities.models import University


def snapshot_verification_badge(user) -> str:
    if getattr(user, "is_student_verified", False):
        return VerificationBadge.STUDENT_VERIFIED
    if getattr(user, "is_verified_poster", False):
        return VerificationBadge.VERIFIED_POSTER
    return VerificationBadge.NONE


def listing_needs_student_eligibility(listing: Listing) -> bool:
    return listing.visibility in (ListingVisibility.STUDENT, ListingVisibility.BOTH)


def listing_has_student_eligibility(listing: Listing) -> bool:
    poster = getattr(listing, "poster", None)
    if poster is not None and getattr(poster, "is_student_verified", False):
        return True
    if not listing.student_eligible_override:
        return False
    return len((listing.student_eligibility_reason or "").strip()) >= 10


def assert_student_eligibility_for_publication(listing: Listing) -> None:
    if listing_needs_student_eligibility(listing) and not listing_has_student_eligibility(
        listing
    ):
        raise ValueError(
            "Student visibility requires a Student Verified poster or an active "
            "admin eligibility mark with a reason of at least 10 characters."
        )


class ModerationHeldError(ValueError):
    """Raised when a poster path tries to republish a moderation-held listing."""


MODERATION_HOLD_MESSAGE = "This listing is under moderation review."


def apply_moderation_hold(listing: Listing, *, reviewer, source: str, reason: str) -> None:
    """
    Set the hold and record an immutable event. Caller owns the transaction and
    the row lock on the listing (PR-9.37, ADR-012/014).
    """
    listing.moderation_hold_at = timezone.now()
    listing.moderation_hold_source = source
    listing.save(
        update_fields=["moderation_hold_at", "moderation_hold_source", "updated_at"]
    )
    ListingModerationEvent.objects.create(
        listing=listing,
        reviewer=reviewer,
        action=ListingModerationAction.HOLD_SET,
        checklist={},
        finding_categories=[],
        finding_fields=[],
        content_fingerprint=public_text_fingerprint(listing),
        override_reason=reason,
    )


def clear_moderation_hold(listing: Listing, *, reviewer, reason: str) -> None:
    """Clear the hold (staff paths only) and record an immutable event."""
    if listing.moderation_hold_at is None:
        return
    listing.moderation_hold_at = None
    listing.moderation_hold_source = ""
    listing.save(
        update_fields=["moderation_hold_at", "moderation_hold_source", "updated_at"]
    )
    ListingModerationEvent.objects.create(
        listing=listing,
        reviewer=reviewer,
        action=ListingModerationAction.HOLD_CLEARED,
        checklist={},
        finding_categories=[],
        finding_fields=[],
        content_fingerprint=public_text_fingerprint(listing),
        override_reason=reason,
    )


def assert_listing_publication_allowed(listing: Listing) -> None:
    """Shared trust gate for approve, restore, and report restore."""
    poster = getattr(listing, "poster", None)
    if poster is None or not getattr(poster, "is_verified_poster", False):
        raise ValueError(
            "Current poster verification is required for publication."
        )
    assert_student_eligibility_for_publication(listing)


def clear_student_eligibility_mark(listing: Listing) -> None:
    listing.student_eligible_override = False
    listing.student_eligibility_reason = ""
    listing.student_eligibility_marked_by = None
    listing.student_eligibility_marked_at = None


def apply_student_eligibility_loss(
    listing: Listing, *, reviewer, reason: str
) -> Listing:
    """
    When a listing loses student eligibility: archive student-only rows and
    downgrade both → general, then record an immutable moderation event.
    """
    reason = (reason or "").strip() or "Student listing eligibility lost."
    with transaction.atomic():
        listing = (
            Listing.objects.select_for_update()
            .select_related("poster")
            .get(pk=listing.pk)
        )
        if listing_has_student_eligibility(listing):
            return listing
        if listing.visibility not in (
            ListingVisibility.STUDENT,
            ListingVisibility.BOTH,
        ):
            clear_student_eligibility_mark(listing)
            listing.save(
                update_fields=[
                    "student_eligible_override",
                    "student_eligibility_reason",
                    "student_eligibility_marked_by",
                    "student_eligibility_marked_at",
                    "updated_at",
                ]
            )
            return listing

        prior_visibility = listing.visibility
        quarantined = False
        update_fields = [
            "visibility",
            "student_eligible_override",
            "student_eligibility_reason",
            "student_eligibility_marked_by",
            "student_eligibility_marked_at",
            "updated_at",
        ]
        if prior_visibility == ListingVisibility.STUDENT:
            if listing.status in (
                ListingStatus.PUBLISHED,
                ListingStatus.PENDING_REVIEW,
            ):
                revoke_listing_media(listing)
                listing.status = ListingStatus.ARCHIVED
                listing.rejection_reason = reason
                update_fields.extend(["status", "rejection_reason"])
                quarantined = True
            listing.visibility = ListingVisibility.GENERAL
        else:
            listing.visibility = ListingVisibility.GENERAL
        clear_student_eligibility_mark(listing)
        listing.save(update_fields=update_fields)
        findings = public_text_disclosure_findings(listing)
        ListingModerationEvent.objects.create(
            listing=listing,
            reviewer=reviewer,
            action=ListingModerationAction.STUDENT_ELIGIBILITY_LOST,
            checklist={},
            finding_categories=sorted({item["category"] for item in findings}),
            finding_fields=sorted({item["field"] for item in findings}),
            content_fingerprint=public_text_fingerprint(listing),
            override_reason=reason,
        )
        if quarantined:
            apply_moderation_hold(
                listing,
                reviewer=reviewer,
                source=ModerationHoldSource.ELIGIBILITY_LOST,
                reason=reason,
            )
    return listing


def apply_student_eligibility_loss_for_poster(user, *, reviewer, reason: str) -> int:
    """Re-evaluate student/both listings after a poster loses Student Verified."""
    affected = 0
    listings = Listing.objects.filter(
        poster_id=user.id,
        visibility__in=[ListingVisibility.STUDENT, ListingVisibility.BOTH],
    )
    for listing in listings.select_related("poster"):
        # Refresh poster flags on the listing relation.
        listing.poster = user
        if listing_has_student_eligibility(listing):
            continue
        apply_student_eligibility_loss(listing, reviewer=reviewer, reason=reason)
        affected += 1
    return affected


def build_edit_snapshot(listing: Listing) -> dict:
    """Capture fields + photo storage names before withdraw-to-draft."""
    return {
        "from_status": listing.status,
        "fields": {
            "title": listing.title,
            "description": listing.description,
            "property_type_id": str(listing.property_type_id),
            "rent_ksh": listing.rent_ksh,
            "deposit_ksh": listing.deposit_ksh,
            "advance_ksh": listing.advance_ksh,
            "bedrooms": listing.bedrooms,
            "is_furnished": listing.is_furnished,
            "utilities": listing.utilities or {},
            "location_text": listing.location_text,
            "lat": str(listing.lat) if listing.lat is not None else None,
            "lng": str(listing.lng) if listing.lng is not None else None,
            "caretaker_name": listing.caretaker_name,
            "caretaker_phone": listing.caretaker_phone,
            "viewing_scheduled_at": (
                listing.viewing_scheduled_at.isoformat()
                if listing.viewing_scheduled_at
                else None
            ),
            "visibility": listing.visibility,
            "university_id": (
                str(listing.university_id) if listing.university_id else None
            ),
        },
        "photos": [
            {
                "id": str(photo.id),
                "image": photo.image.name,
                "quarantine_image": photo.quarantine_image.name,
                "normalized_image": photo.normalized_image.name,
                "published_image": photo.published_image.name,
                "sort_order": photo.sort_order,
            }
            for photo in listing.photos.all()
        ],
    }


def _restore_photos_from_snapshot(listing: Listing, photo_snaps: list) -> None:
    desired = [entry for entry in (photo_snaps or []) if entry.get("id")]
    desired_ids = {entry["id"] for entry in desired}
    for photo in list(listing.photos.all()):
        if str(photo.id) not in desired_ids:
            photo.delete()
    existing = {str(photo.id): photo for photo in listing.photos.all()}
    for entry in desired:
        photo = existing.get(entry["id"])
        if photo is None:
            # The snapshot only restores rows that still exist. Keeping the
            # private blob means PR-9.11 can later reconcile any orphan safely.
            continue
        photo.image.name = entry.get("image") or ""
        photo.quarantine_image.name = entry.get("quarantine_image") or ""
        photo.normalized_image.name = entry.get("normalized_image") or ""
        # published_image is intentionally NOT restored here (PR-9.44 / ADR-012).
        # cancel_listing_edit calls publish_listing_media after this function to
        # regenerate the derivative from normalized_image, so a stale blob name
        # (whose underlying file may have been deleted by revoke_listing_media's
        # on_commit callback) is never written back to the DB.
        photo.sort_order = int(entry.get("sort_order") or 0)
        photo.save(
            update_fields=[
                "image",
                "quarantine_image",
                "normalized_image",
                "sort_order",
            ]
        )


def publish_listing_media(listing: Listing) -> None:
    """Copy private normalized photos into the state-bound public projection.

    The poster row lock is held across the quota check and the derivative write.
    A model-update failure deletes derivatives written in this attempt.
    """

    def _publish() -> None:
        poster = User.objects.select_for_update().get(pk=listing.poster_id)
        photos = list(ListingPhoto.objects.select_for_update().filter(listing=listing))
        payloads = []
        additional = 0
        for photo in photos:
            if photo.published_image or not photo.normalized_image:
                continue
            photo.normalized_image.open("rb")
            try:
                data = photo.normalized_image.read()
            finally:
                photo.normalized_image.close()
            payloads.append((photo, data))
            additional += len(data)
        if additional:
            try:
                ensure_listing_quota(poster, additional)
            except MediaValidationError as exc:
                raise ValueError(str(exc)) from exc
        written: list[str] = []
        try:
            for photo, data in payloads:
                derivative = ContentFile(data, name="approved.jpg")
                photo.published_image.save("approved.jpg", derivative, save=False)
                written.append(photo.published_image.name)
                photo.save(update_fields=["published_image"])
        except Exception:
            from apps.verification.storage import private_media_storage

            for name in written:
                if name and private_media_storage.exists(name):
                    private_media_storage.delete(name)
            raise

    if transaction.get_connection().in_atomic_block:
        _publish()
    else:
        with transaction.atomic():
            _publish()


def revoke_listing_media(listing: Listing) -> None:
    """Remove the public projection and durably delete the old projection blob."""
    for photo in ListingPhoto.objects.select_for_update().filter(
        listing=listing, published_image__gt=""
    ):
        photo.published_image = ""
        # A model save lets lifecycle signals capture the old storage key.
        photo.save(update_fields=["published_image"])


def cancel_listing_edit(listing: Listing) -> Listing:
    """Restore pre-edit snapshot and prior published/archived status."""
    with transaction.atomic():
        listing = (
            Listing.objects.select_for_update()
            .select_related("poster")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        if listing.status != ListingStatus.DRAFT:
            raise ValueError("Only draft listings can cancel an edit.")
        if listing.moderation_hold_at is not None:
            raise ModerationHeldError(MODERATION_HOLD_MESSAGE)
        snapshot = listing.edit_snapshot
        if not snapshot or not isinstance(snapshot, dict):
            raise ValueError("This listing has no cancelable edit session.")
        from_status = snapshot.get("from_status")
        if from_status not in (ListingStatus.PUBLISHED, ListingStatus.ARCHIVED):
            raise ValueError("Invalid edit snapshot.")
        fields = snapshot.get("fields") or {}
        property_type_id = fields.get("property_type_id")
        if not property_type_id:
            raise ValueError("Invalid edit snapshot.")
        try:
            property_type = PropertyType.objects.get(pk=property_type_id)
        except PropertyType.DoesNotExist as exc:
            raise ValueError("Property type from snapshot no longer exists.") from exc

        university = None
        university_id = fields.get("university_id")
        if university_id:
            try:
                university = University.objects.get(pk=university_id)
            except University.DoesNotExist as exc:
                raise ValueError("University from snapshot no longer exists.") from exc
        if from_status == ListingStatus.PUBLISHED and not listing.poster.is_verified_poster:
            raise ValueError("Current poster verification is required to restore publication.")
        if from_status == ListingStatus.PUBLISHED:
            # Evaluate restored visibility against current poster + mark state.
            pending_visibility = fields.get("visibility") or listing.visibility
            listing.visibility = pending_visibility
            assert_student_eligibility_for_publication(listing)

        viewing_raw = fields.get("viewing_scheduled_at")
        listing.title = fields.get("title") or listing.title
        listing.description = fields.get("description") or ""
        listing.property_type = property_type
        listing.rent_ksh = int(fields.get("rent_ksh") or listing.rent_ksh)
        listing.deposit_ksh = fields.get("deposit_ksh")
        listing.advance_ksh = fields.get("advance_ksh")
        listing.bedrooms = int(fields.get("bedrooms") or 0)
        listing.is_furnished = bool(fields.get("is_furnished"))
        listing.utilities = fields.get("utilities") or {}
        listing.location_text = fields.get("location_text") or listing.location_text
        listing.lat = fields.get("lat")
        listing.lng = fields.get("lng")
        listing.caretaker_name = fields.get("caretaker_name") or ""
        listing.caretaker_phone = fields.get("caretaker_phone") or ""
        listing.viewing_scheduled_at = parse_datetime(viewing_raw) if viewing_raw else None
        listing.visibility = fields.get("visibility") or listing.visibility
        listing.university = university
        listing.status = from_status
        listing.edit_snapshot = None
        listing.save()
        _restore_photos_from_snapshot(listing, snapshot.get("photos") or [])
        if from_status == ListingStatus.PUBLISHED:
            # Regenerate the public derivative from normalized_image (PR-9.44,
            # ADR-012).  _restore_photos_from_snapshot never writes published_image,
            # so publish_listing_media always regenerates from scratch here rather
            # than finding an existing derivative and skipping the photo.
            publish_listing_media(listing)
    return listing


def submit_listing(listing: Listing) -> Listing:
    with transaction.atomic():
        listing = Listing.objects.select_for_update().select_related("poster").get(
            pk=listing.pk
        )
        if listing.status not in (ListingStatus.DRAFT, ListingStatus.REJECTED):
            raise ValueError("Only draft or rejected listings can be submitted.")
        if not listing.poster.is_verified_poster:
            raise ValueError("Current poster verification is required to submit a listing.")
        # Student eligibility is decided at moderation (Student Verified or admin mark).
        # Submit only requires verified poster + university for student/both (serializer).
        listing.status = ListingStatus.PENDING_REVIEW
        listing.rejection_reason = ""
        listing.edit_snapshot = None
        listing.save(
            update_fields=[
                "status",
                "rejection_reason",
                "edit_snapshot",
                "updated_at",
            ]
        )
    return listing


_MODERATION_CHECKLIST_KEYS = (
    "photos_match_description",
    "rent_plausible",
    "location_matches_area",
    "visibility_correct",
)


def _normalise_public_text(value: str) -> str:
    value = (value or "").lower()
    value = re.sub(r"\s*(?:\[at\]|\(at\)|\sat\s)\s*", "@", value)
    value = re.sub(r"\s*(?:\[dot\]|\(dot\)|\sdot\s)\s*", ".", value)
    # Keep dots after expanding "dot" so the normalised text can still be
    # checked with the same e-mail and URL patterns as ordinary copy.
    return re.sub(r"[^a-z0-9@.]+", "", value)


def text_disclosure_findings(fields: dict[str, str]) -> list[dict[str, str]]:
    """Scan named public text fields; return non-PII categories and field names."""
    findings: list[dict[str, str]] = []
    phone = re.compile(r"(?<!\d)(?:\+?254|0)?[\s().-]*7\d(?:[\s().-]*\d){7}(?!\d)")
    email = re.compile(r"[\w.+-]+\s*@\s*[\w-]+\s*(?:\.|\[dot\]|\(dot\))\s*[a-z]{2,}", re.I)
    url = re.compile(r"(?:https?://|www\.|[\w-]+\s*(?:\.|\[dot\]|\(dot\))\s*(?:com|co\.ke|ke|org|net))", re.I)
    payment = re.compile(r"\b(?:mpesa|m-pesa|paybill|till(?:\s+number)?|send\s+(?:money|deposit)|bank\s+transfer)\b", re.I)
    address = re.compile(r"\b(?:house|plot|flat|apartment|door)\s*#?\s*\d+\b.*\b(?:road|rd|street|st|avenue|ave|lane)\b|\b\d+\s+\w+(?:\s+\w+){0,2}\s+(?:road|rd|street|st|avenue|ave|lane)\b", re.I)
    checks = (
        ("phone", phone),
        ("email", email),
        ("url", url),
        ("payment_instruction", payment),
        ("exact_address", address),
    )
    for field, raw in fields.items():
        normalised = _normalise_public_text(raw)
        for category, pattern in checks:
            if pattern.search(raw or "") or (
                category in {"phone", "email", "url"} and pattern.search(normalised)
            ):
                findings.append({"field": field, "category": category})
    return findings


def public_text_disclosure_findings(listing: Listing) -> list[dict[str, str]]:
    """Return non-PII categories/fields that require moderator review."""
    return text_disclosure_findings(
        {
            "title": listing.title,
            "description": listing.description,
            "location_text": listing.location_text,
        }
    )


def public_text_fingerprint(listing: Listing) -> str:
    payload = "\x1f".join(
        [listing.title or "", listing.description or "", listing.location_text or ""]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _validated_checklist(checklist: dict | None) -> dict:
    checklist = checklist or {}
    missing = [key for key in _MODERATION_CHECKLIST_KEYS if checklist.get(key) is not True]
    if missing:
        raise ValueError("Complete the listing moderation checklist before approval.")
    return {key: True for key in _MODERATION_CHECKLIST_KEYS}


def approve_listing(
    listing: Listing,
    *,
    reviewer,
    checklist: dict | None = None,
    override_reason: str = "",
    student_eligible_override: bool | None = None,
    student_eligibility_reason: str = "",
) -> Listing:
    with transaction.atomic():
        User.objects.select_for_update().get(pk=listing.poster_id)
        listing = Listing.objects.select_for_update().select_related("poster").get(pk=listing.pk)
        if listing.status != ListingStatus.PENDING_REVIEW:
            raise ValueError("Only pending listings can be approved.")
        if not listing.poster.is_verified_poster:
            raise ValueError("Current poster verification is required for publication.")
        if (
            listing.property_type_id
            and listing.property_type.status not in PUBLIC_PROPERTY_TYPE_STATUSES
        ):
            raise ValueError(
                "Approve the custom property type before approving the listing."
            )
        checked = _validated_checklist(checklist)
        findings = public_text_disclosure_findings(listing)
        override_reason = (override_reason or "").strip()
        if findings and len(override_reason) < 10:
            raise ValueError(
                "Flagged public text requires a moderator override reason of at least 10 characters."
            )
        eligibility_reason = (student_eligibility_reason or "").strip()
        if student_eligible_override is True:
            if len(eligibility_reason) < 10:
                raise ValueError(
                    "student_eligibility_reason must be at least 10 characters when "
                    "student_eligible_override is set."
                )
            listing.student_eligible_override = True
            listing.student_eligibility_reason = eligibility_reason
            listing.student_eligibility_marked_by = reviewer
            listing.student_eligibility_marked_at = timezone.now()
        elif student_eligible_override is False:
            clear_student_eligibility_mark(listing)
        # Shared gate after optional student-eligibility mark mutation.
        assert_listing_publication_allowed(listing)
        publish_listing_media(listing)
        listing.status = ListingStatus.PUBLISHED
        listing.published_at = timezone.now()
        listing.verification_badge = snapshot_verification_badge(listing.poster)
        listing.rejection_reason = ""
        listing.save(
            update_fields=[
                "status",
                "published_at",
                "verification_badge",
                "rejection_reason",
                "student_eligible_override",
                "student_eligibility_reason",
                "student_eligibility_marked_by",
                "student_eligibility_marked_at",
                "updated_at",
            ]
        )
        ListingModerationEvent.objects.create(
            listing=listing,
            reviewer=reviewer,
            action=(
                ListingModerationAction.APPROVED_OVERRIDE
                if findings
                else ListingModerationAction.APPROVED
            ),
            checklist=checked,
            finding_categories=sorted({item["category"] for item in findings}),
            finding_fields=sorted({item["field"] for item in findings}),
            content_fingerprint=public_text_fingerprint(listing),
            override_reason=override_reason,
        )
        # Staff re-approval is the only submit-path way to lift a hold.
        clear_moderation_hold(
            listing,
            reviewer=reviewer,
            reason=override_reason or "Cleared by staff re-approval.",
        )
    return listing


def reject_listing(listing: Listing, *, reviewer, reason: str) -> Listing:
    with transaction.atomic():
        listing = Listing.objects.select_for_update().get(pk=listing.pk)
        if listing.status != ListingStatus.PENDING_REVIEW:
            raise ValueError("Only pending listings can be rejected.")
        revoke_listing_media(listing)
        listing.status = ListingStatus.REJECTED
        listing.rejection_reason = reason.strip()
        listing.save(update_fields=["status", "rejection_reason", "updated_at"])
        findings = public_text_disclosure_findings(listing)
        ListingModerationEvent.objects.create(
            listing=listing,
            reviewer=reviewer,
            action=ListingModerationAction.REJECTED,
            checklist={},
            finding_categories=sorted({item["category"] for item in findings}),
            finding_fields=sorted({item["field"] for item in findings}),
            content_fingerprint=public_text_fingerprint(listing),
            override_reason=listing.rejection_reason,
        )
    return listing


def restore_listing_publication(
    listing: Listing, *, clear_hold_by=None, clear_hold_reason: str = ""
) -> Listing:
    """
    Sole locked path that republishes an archived listing and its media.

    Used by poster restore, report restore, and any Admin-facing restore action.
    A moderation hold blocks it unless a staff caller passes ``clear_hold_by``,
    which clears the hold in the same transaction (PR-9.37).
    """
    with transaction.atomic():
        # Lock order (PR-9.37): Listing, then poster User, then Report rows.
        # ``of=("self",)`` keeps the join from taking the User lock early.
        listing = (
            Listing.objects.select_for_update(of=("self",))
            .select_related("poster")
            .get(pk=listing.pk)
        )
        User.objects.select_for_update().get(pk=listing.poster_id)
        if listing.status != ListingStatus.ARCHIVED:
            raise ValueError("Only archived listings can be restored.")
        if listing.moderation_hold_at is not None and clear_hold_by is None:
            raise ModerationHeldError(MODERATION_HOLD_MESSAGE)
        assert_listing_publication_allowed(listing)
        listing.status = ListingStatus.PUBLISHED
        listing.rejection_reason = ""
        listing.save(update_fields=["status", "rejection_reason", "updated_at"])
        publish_listing_media(listing)
        if clear_hold_by is not None:
            clear_moderation_hold(
                listing, reviewer=clear_hold_by, reason=clear_hold_reason
            )
    return listing


OPEN_REPORTS_PER_USER = 10


class ReportQuotaError(ValueError):
    pass


def submit_listing_report(*, listing, reporter, reason: str, details: str) -> Report:
    """Coalesce an open duplicate and cap how many open reports one account holds."""
    with transaction.atomic():
        User.objects.select_for_update().get(pk=reporter.pk)
        existing = (
            Report.objects.filter(
                listing=listing,
                reporter=reporter,
                reason=reason,
                status=ReportStatus.OPEN,
            )
            .order_by("created_at")
            .first()
        )
        if existing is not None:
            return existing
        open_count = Report.objects.filter(
            reporter=reporter, status=ReportStatus.OPEN
        ).count()
        if open_count >= OPEN_REPORTS_PER_USER:
            raise ReportQuotaError("Open report quota exceeded.")
        return Report.objects.create(
            listing=listing,
            reporter=reporter,
            reason=reason,
            details=details,
        )


def resolve_report(report: Report, *, reviewer, status: str, reason: str) -> Report:
    if status not in (ReportStatus.WARNED, ReportStatus.TAKEN_DOWN, ReportStatus.DISMISSED, ReportStatus.RESTORED):
        raise ValueError("Unsupported enforcement action.")
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise ValueError("An enforcement reason of at least 10 characters is required.")
    with transaction.atomic():
        # Lock order (PR-9.37): Listing first, then Report, matching
        # restore_listing_publication (Listing, poster User). Reports against the
        # same listing serialize on the Listing row, so a take-down and a restore
        # cannot publish/revoke media out of order or deadlock.
        listing_id = Report.objects.values_list("listing_id", flat=True).get(pk=report.pk)
        listing = Listing.objects.select_for_update().get(pk=listing_id)
        report = Report.objects.select_for_update().get(pk=report.pk)
        if report.status != ReportStatus.OPEN and status != ReportStatus.RESTORED:
            raise ValueError("This report has already been resolved.")
        if listing.poster_tombstone_digest and status in (
            ReportStatus.TAKEN_DOWN,
            ReportStatus.RESTORED,
        ):
            # ADR-017: an erased poster's shell is never public again.
            raise ValueError("The listing subject has erased their account.")
        if status == ReportStatus.TAKEN_DOWN:
            # ADR-012 (amended PR-9.57): take-down accepts every non-archived
            # state so a reported poster cannot evade enforcement by withdrawing
            # and resubmitting. Allowed transitions:
            #   published     → archived  (revoke media; remove from browse)
            #   pending_review→ draft     (remove from approval queue; hold blocks
            #                              cancel-edit and republish)
            #   draft         → draft     (hold blocks cancel-edit and republish)
            _TAKEDOWN_ALLOWED = frozenset({
                ListingStatus.PUBLISHED,
                ListingStatus.DRAFT,
                ListingStatus.PENDING_REVIEW,
            })
            if listing.status not in _TAKEDOWN_ALLOWED:
                raise ValueError("Only a non-archived listing can be taken down.")
            revoke_listing_media(listing)
            if listing.status == ListingStatus.PUBLISHED:
                listing.status = ListingStatus.ARCHIVED
                listing.save(update_fields=["status", "updated_at"])
            elif listing.status == ListingStatus.PENDING_REVIEW:
                # Remove from the approval queue; the hold set below blocks
                # the poster from republishing without staff review.
                listing.status = ListingStatus.DRAFT
                listing.save(update_fields=["status", "updated_at"])
            # DRAFT stays DRAFT; the hold set below blocks cancel-edit and
            # any direct republish attempt.
            apply_moderation_hold(
                listing,
                reviewer=reviewer,
                source=ModerationHoldSource.REPORT_TAKEDOWN,
                reason=reason,
            )
        if status == ReportStatus.RESTORED:
            if report.status != ReportStatus.TAKEN_DOWN:
                raise ValueError("Only a taken-down report can be restored.")
            # Shared publication primitive re-locks the listing and rechecks trust.
            if listing.status == ListingStatus.DRAFT and listing.moderation_hold_at:
                # Withdrawn draft: lifting the hold lets the poster cancel-edit.
                clear_moderation_hold(listing, reviewer=reviewer, reason=reason)
            else:
                try:
                    listing = restore_listing_publication(
                        listing, clear_hold_by=reviewer, clear_hold_reason=reason
                    )
                except ValueError as exc:
                    # Keep the listing archived when verification/eligibility fails.
                    raise ValueError(str(exc)) from exc
        report.status = status
        report.resolved_by = reviewer
        report.save(update_fields=["status", "resolved_by"])
        ReportEnforcementEvent.objects.create(
            report=report, actor=reviewer, action=status, reason=reason
        )
    return report


def haversine_km(
    lat1: float, lng1: float, lat2: float, lng2: float
) -> float:
    """Great-circle distance between two WGS84 points in kilometres."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def _parse_bool(raw: str | None) -> bool | None:
    if raw is None or raw == "":
        return None
    lowered = raw.strip().lower()
    if lowered in ("1", "true", "yes"):
        return True
    if lowered in ("0", "false", "no"):
        return False
    return None


def _parse_int(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _parse_decimal(raw: str | None) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not value.is_finite():
        return None
    return value


_PUBLIC_LISTING_FILTERS = {
    "mode",
    "university_id",
    "location",
    "budget_min",
    "budget_max",
    "property_type",
    "bedrooms",
    "furnished",
    "utilities",
    "verification_badge",
    "max_distance_km",
    "page",
    "page_size",
}


def validate_public_listing_filters(params) -> None:
    unknown = set(params.keys()) - _PUBLIC_LISTING_FILTERS
    if unknown:
        raise ValueError("Unsupported listing filter.")
    for key in ("location", "property_type", "verification_badge"):
        if len((params.get(key) or "").strip()) > 120:
            raise ValueError("Listing filter is too long.")
    university_id = params.get("university_id")
    if university_id:
        try:
            uuid.UUID(str(university_id))
        except (TypeError, ValueError) as exc:
            raise ValueError("university_id must be a UUID.") from exc
    utilities = params.getlist("utilities") if hasattr(params, "getlist") else []
    if len(utilities) > 20 or any(
        not re.fullmatch(r"[a-z_]{1,40}", value or "") for value in utilities
    ):
        raise ValueError("Invalid utilities filter.")
    if utilities:
        # Allowlist: only keys in the admin-managed utility catalogue (NF-SEC-069).
        known = set(UtilityOption.objects.filter(key__in=utilities).values_list("key", flat=True))
        if not set(utilities) <= known:
            raise ValueError("Invalid utilities filter.")
    for key in ("budget_min", "budget_max", "bedrooms", "page", "page_size"):
        raw = params.get(key)
        if raw not in (None, "") and _parse_int(raw) is None:
            raise ValueError(f"{key} must be an integer.")
    distance = params.get("max_distance_km")
    parsed_distance = _parse_decimal(distance)
    if distance not in (None, "") and (
        parsed_distance is None or parsed_distance < 0 or parsed_distance > 100
    ):
        raise ValueError("max_distance_km must be between 0 and 100.")
def filter_public_listings(qs: QuerySet[Listing], params) -> QuerySet[Listing]:
    """Apply public browse filters from query params onto a published listings QS."""
    mode = (params.get("mode") or "").strip().lower()
    if mode == "student":
        qs = qs.filter(
            visibility__in=[ListingVisibility.STUDENT, ListingVisibility.BOTH]
        ).filter(
            Q(poster__is_student_verified=True) | Q(student_eligible_override=True)
        )
    elif mode == "general":
        qs = qs.filter(
            visibility__in=[ListingVisibility.GENERAL, ListingVisibility.BOTH]
        )

    university_id = params.get("university_id")
    if university_id:
        qs = qs.filter(university_id=university_id)

    location = (params.get("location") or "").strip()
    if location:
        qs = qs.filter(location_text__icontains=location)

    budget_min = _parse_int(params.get("budget_min"))
    if budget_min is not None:
        qs = qs.filter(rent_ksh__gte=budget_min)

    budget_max = _parse_int(params.get("budget_max"))
    if budget_max is not None:
        qs = qs.filter(rent_ksh__lte=budget_max)

    property_type = params.get("property_type")
    if property_type:
        try:
            uuid.UUID(str(property_type))
            qs = qs.filter(property_type_id=property_type)
        except (TypeError, ValueError):
            qs = qs.filter(property_type__slug=property_type)

    bedrooms = _parse_int(params.get("bedrooms"))
    if bedrooms is not None:
        qs = qs.filter(bedrooms=bedrooms)

    furnished = _parse_bool(params.get("furnished"))
    if furnished is not None:
        qs = qs.filter(is_furnished=furnished)

    utilities = params.getlist("utilities") if hasattr(params, "getlist") else []
    if not utilities:
        single = params.get("utilities")
        if single:
            utilities = [single]
    for key in utilities:
        key = (key or "").strip()
        if key:
            # Containment treats ``key`` as data, never as a JSONField lookup name.
            qs = qs.filter(utilities__contains={key: True})

    badge = (params.get("verification_badge") or "").strip()
    if badge:
        qs = qs.filter(verification_badge=badge)

    max_distance_km = _parse_decimal(params.get("max_distance_km"))
    if max_distance_km is not None and max_distance_km >= 0:
        origin_lat = None
        origin_lng = None
        if university_id:
            try:
                uni = University.objects.get(pk=university_id)
                if uni.campus_lat is not None and uni.campus_lng is not None:
                    origin_lat = float(uni.campus_lat)
                    origin_lng = float(uni.campus_lng)
            except (University.DoesNotExist, TypeError, ValueError):
                pass
        if origin_lat is not None and origin_lng is not None:
            matching_ids = []
            candidates = (
                qs.filter(lat__isnull=False, lng__isnull=False)
                .order_by("id")
                .values_list("id", "lat", "lng")
            )[:500]
            for listing_id, lat, lng in candidates:
                # Public filters must use the same approximate cell the API returns
                # (NF-SEC-003): exact stored coordinates never classify distance.
                approx_lat, approx_lng = fuzz_coordinates(Decimal(lat), Decimal(lng))
                dist = haversine_km(
                    origin_lat,
                    origin_lng,
                    float(approx_lat),
                    float(approx_lng),
                )
                if dist <= float(max_distance_km):
                    matching_ids.append(listing_id)
            qs = qs.filter(id__in=matching_ids)

    return qs


def paginate_queryset(qs: QuerySet, params, *, default_page_size: int = 20):
    page = _parse_int(params.get("page")) or 1
    page_size = _parse_int(params.get("page_size")) or default_page_size
    page = max(page, 1)
    page_size = min(max(page_size, 1), 50)
    total = qs.count()
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "results": list(qs[start:end]),
    }


# ~400 m latitude step; longitude uses the same grid for deterministic public pins.
_PIN_GRID_DEG = Decimal("0.0036")


def contact_allowed(user, listing: Listing) -> bool:
    """PR-9.1: contact requires an explicitly authorised viewing party."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_staff", False) or listing.poster_id == getattr(user, "id", None):
        return True
    return active_disclosure_grant(user, listing) is not None


def active_disclosure_grant(user, listing: Listing) -> ListingDisclosureGrant | None:
    """Newest active grant row held by ``user`` for ``listing``.

    PR-9.75 / ADR-004: the holder of a ``seeker`` row is ``seeker``; the holder
    of a ``scout`` row is ``assigned_scout``. A scout row counts only while two
    read-time locks hold: the user is an active account with the scout role, and
    the user is still the assigned scout of a brief of that row's seeker.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    from apps.scouts.models import ScoutBrief

    holder = Q(party=GrantParty.SEEKER, seeker=user)
    if user.is_active and getattr(user, "role", None) == Role.SCOUT:
        holder |= (
            Q(party=GrantParty.SCOUT, assigned_scout=user)
            & Exists(
                ScoutBrief.objects.filter(
                    assigned_scout=user, client_id=OuterRef("seeker_id")
                )
            )
        )
    return (
        ListingDisclosureGrant.objects.filter(
            listing=listing,
            revoked_at__isnull=True,
            expires_at__gt=timezone.now(),
        )
        .filter(holder)
        .order_by("-issued_at")
        .first()
    )


def revoke_scout_held_grants(*, scout_id, seeker_id=None, revoked_by, reason: str) -> int:
    """PR-9.75: bulk-revoke active scout rows held by ``scout_id``.

    Seeker rows are never touched, even when they name the same scout as
    viewing context.
    """
    grants = ListingDisclosureGrant.objects.filter(
        party=GrantParty.SCOUT, assigned_scout_id=scout_id, revoked_at__isnull=True
    )
    if seeker_id is not None:
        grants = grants.filter(seeker_id=seeker_id)
    return grants.update(
        revoked_at=timezone.now(), revoked_by=revoked_by, revocation_reason=reason
    )


def create_disclosure_grant(
    *, listing: Listing, seeker, assigned_scout, issuer, scheduled_for
) -> list[ListingDisclosureGrant]:
    """Issue one seeker row and one scout row sharing ``pair_id`` (seeker first)."""
    if listing.status != ListingStatus.PUBLISHED:
        raise ValueError("Disclosure grants can only be issued for published listings.")
    if seeker.role not in (Role.SEEKER, Role.STUDENT) or not seeker.is_active:
        raise ValueError("Disclosure recipient must be an active Seeker or Student account.")
    if assigned_scout.role != Role.SCOUT or not assigned_scout.is_active:
        raise ValueError("Assigned viewing contact must be an active Scout account.")
    pair_id = uuid.uuid4()
    expires_at = timezone.now() + timedelta(days=7)
    with transaction.atomic():
        return [
            ListingDisclosureGrant.objects.create(
                listing=listing,
                seeker=seeker,
                assigned_scout=assigned_scout,
                issued_by=issuer,
                scheduled_for=scheduled_for,
                expires_at=expires_at,
                party=party,
                pair_id=pair_id,
            )
            for party in (GrantParty.SEEKER, GrantParty.SCOUT)
        ]


def revoke_disclosure_grant(grant: ListingDisclosureGrant, *, reviewer, reason: str):
    if grant.revoked_at is not None:
        raise ValueError("Disclosure grant has already been revoked.")
    grant.revoked_at = timezone.now()
    grant.revoked_by = reviewer
    grant.revocation_reason = reason.strip()
    grant.save(update_fields=["revoked_at", "revoked_by", "revocation_reason"])
    return grant


def record_contact_access(*, listing: Listing, actor, decision: str, grant=None) -> None:
    ListingDisclosureAccessEvent.objects.create(
        listing=listing,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        grant=grant,
        decision=decision,
    )


def exact_pin_allowed(user, listing: Listing) -> bool:
    """Exact location follows the active, revocable viewing grant."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_staff", False):
        return True
    if listing.poster_id == getattr(user, "id", None):
        return True
    return active_disclosure_grant(user, listing) is not None


def move_in_total(listing: Listing) -> int:
    return (
        int(listing.rent_ksh)
        + int(listing.deposit_ksh or 0)
        + int(listing.advance_ksh or 0)
    )


def _snap_to_grid(value: Decimal) -> Decimal:
    step = _PIN_GRID_DEG
    cells = (value / step).to_integral_value(rounding=ROUND_FLOOR)
    return (cells * step) + (step / 2)


def fuzz_coordinates(lat: Decimal, lng: Decimal) -> tuple[Decimal, Decimal]:
    """Deterministic ~400 m grid snap for public approximate pins."""
    return _snap_to_grid(Decimal(lat)), _snap_to_grid(Decimal(lng))


def public_pin_payload(listing: Listing, viewer) -> dict:
    """
    Public map payload. Exact coords only when exact_pin_allowed passes.
    Poster/staff and active grant holders unlock; all other viewers get a
    fuzzed approximate pin.
    """
    if listing.lat is None or listing.lng is None:
        return {"lat": None, "lng": None, "pin_precision": "none"}

    if exact_pin_allowed(viewer, listing):
        return {
            "lat": listing.lat,
            "lng": listing.lng,
            "pin_precision": "exact",
        }

    fuzzed_lat, fuzzed_lng = fuzz_coordinates(listing.lat, listing.lng)
    return {
        "lat": fuzzed_lat,
        "lng": fuzzed_lng,
        "pin_precision": "approximate",
    }


class PropertyTypeNameError(ValueError):
    """A custom property type name cannot be accepted (shown to the poster)."""


def validate_custom_property_type_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise PropertyTypeNameError("Property type name is required.")
    if text_disclosure_findings({"custom_property_type_name": name}):
        raise PropertyTypeNameError(
            "Property type names cannot contain contact details, links, or "
            "payment instructions."
        )
    return name


def discard_unused_pending_types(user) -> None:
    """Drop a poster's pending names that no listing uses any more."""
    PropertyType.objects.filter(
        created_by=user,
        status=PropertyTypeStatus.PENDING,
        listings__isnull=True,
    ).delete()


def resolve_custom_property_type(
    user, name: str, *, replacing: PropertyType | None = None
) -> PropertyType:
    """Return the type for a poster-supplied name; new names start pending."""
    name = validate_custom_property_type_name(name)
    key = normalize_property_type_name(name)
    with transaction.atomic():
        # Serialise per account so the pending cap cannot be raced.
        User.objects.select_for_update().get(pk=user.pk)
        existing = PropertyType.objects.filter(normalized_name=key).first()
        if existing is not None:
            if existing.status in PUBLIC_PROPERTY_TYPE_STATUSES:
                return existing
            if (
                existing.status == PropertyTypeStatus.PENDING
                and existing.created_by_id == user.pk
            ):
                return existing
            raise PropertyTypeNameError("This property type name is not available.")
        discard_unused_pending_types(user)
        pending = PropertyType.objects.filter(
            created_by=user, status=PropertyTypeStatus.PENDING
        ).count()
        if (
            replacing is not None
            and replacing.status == PropertyTypeStatus.PENDING
            and replacing.created_by_id == user.pk
            and replacing.listings.count() == 1
        ):
            # The listing's own pending name is discarded after the swap.
            pending -= 1
        if pending >= PropertyType.MAX_PENDING_PER_ACCOUNT:
            raise PropertyTypeNameError(
                "You already have the maximum number of custom property types "
                "awaiting review."
            )
        return PropertyType.objects.create(
            name=name,
            is_system=False,
            status=PropertyTypeStatus.PENDING,
            created_by=user,
        )


def moderate_property_type(property_type: PropertyType, *, approve: bool) -> PropertyType:
    with transaction.atomic():
        locked = PropertyType.objects.select_for_update().get(pk=property_type.pk)
        if locked.status != PropertyTypeStatus.PENDING:
            raise ValueError("Only pending property types can be moderated.")
        locked.status = (
            PropertyTypeStatus.APPROVED if approve else PropertyTypeStatus.REJECTED
        )
        locked.save(update_fields=["status"])
    return locked
