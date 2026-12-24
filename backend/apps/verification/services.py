import uuid

from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.listings.models import (
    Listing,
    ListingModerationAction,
    ListingModerationEvent,
    ListingStatus,
    ModerationHoldSource,
)
from apps.listings.services import (
    apply_moderation_hold,
    public_text_disclosure_findings,
    public_text_fingerprint,
    revoke_listing_media,
)
from apps.verification.emails import send_verification_decision_email
from apps.verification.models import (
    MANUAL_REVIEW_ATTESTATION_KEYS,
    VerificationApplication,
    VerificationAssuranceLevel,
    VerificationDecisionAction,
    VerificationDecisionEvent,
    VerificationStatus,
    VerificationVaultAccessEvent,
)


def record_vault_access(*, application, actor, field: str, decision: str, request_id=None) -> None:
    """Record no document contents, names, token, or network metadata."""
    try:
        correlation = uuid.UUID(str(request_id)) if request_id else uuid.uuid4()
    except (TypeError, ValueError):
        correlation = uuid.uuid4()
    VerificationVaultAccessEvent.objects.create(
        application=application,
        actor=actor if getattr(actor, "is_authenticated", False) else None,
        field=field[:32],
        decision=decision,
        request_id=correlation,
    )


def approve_application(
    application: VerificationApplication, *, reviewer, attestation: dict
) -> VerificationApplication:
    if set(attestation) != set(MANUAL_REVIEW_ATTESTATION_KEYS) or not all(
        attestation.get(key) is True for key in MANUAL_REVIEW_ATTESTATION_KEYS
    ):
        raise ValueError("Complete every manual identity-review attestation item.")
    with transaction.atomic():
        application = (
            VerificationApplication.objects.select_for_update()
            .select_related("user")
            .get(pk=application.pk)
        )
        if application.status != VerificationStatus.PENDING:
            return application
        user = User.objects.select_for_update().get(pk=application.user_id)
        user.is_verified_poster = True
        if application.approval_letter:
            user.is_student_verified = True
        user.save(update_fields=["is_verified_poster", "is_student_verified"])

        application.status = VerificationStatus.APPROVED
        application.reviewed_by = reviewer
        application.reviewed_at = timezone.now()
        application.assurance_level = VerificationAssuranceLevel.MANUAL_SUBMITTED_PHOTO
        application.reviewer_attestation = attestation
        application.attested_at = application.reviewed_at
        application.save(
            update_fields=[
                "status",
                "reviewed_by",
                "reviewed_at",
                "assurance_level",
                "reviewer_attestation",
                "attested_at",
                "updated_at",
            ]
        )
        VerificationDecisionEvent.objects.create(
            application=application,
            actor=reviewer,
            action=VerificationDecisionAction.APPROVED,
        )
        transaction.on_commit(lambda: send_verification_decision_email(application))
    return application


def reject_application(
    application: VerificationApplication, *, reviewer, notes: str
) -> VerificationApplication:
    with transaction.atomic():
        application = VerificationApplication.objects.select_for_update().get(
            pk=application.pk
        )
        if application.status != VerificationStatus.PENDING:
            return application
        application.status = VerificationStatus.REJECTED
        application.notes = notes.strip()
        application.reviewed_by = reviewer
        application.reviewed_at = timezone.now()
        application.save(
            update_fields=["status", "notes", "reviewed_by", "reviewed_at", "updated_at"]
        )
        VerificationDecisionEvent.objects.create(
            application=application,
            actor=reviewer,
            action=VerificationDecisionAction.REJECTED,
            reason=application.notes,
        )
        transaction.on_commit(lambda: send_verification_decision_email(application))
    return application


def revoke_application(
    application: VerificationApplication, *, reviewer, reason: str
) -> VerificationApplication:
    """Revoke an approved assurance record and quarantine affected listings."""
    reason = (reason or "").strip()
    if len(reason) < 3:
        raise ValueError("A revocation reason of at least 3 characters is required.")
    with transaction.atomic():
        application = (
            VerificationApplication.objects.select_for_update()
            .select_related("user")
            .get(pk=application.pk)
        )
        if application.status != VerificationStatus.APPROVED:
            return application
        user = User.objects.select_for_update().get(pk=application.user_id)
        application.status = VerificationStatus.REVOKED
        application.notes = reason
        application.reviewed_by = reviewer
        application.reviewed_at = timezone.now()
        application.save(
            update_fields=["status", "notes", "reviewed_by", "reviewed_at", "updated_at"]
        )
        other_approved = VerificationApplication.objects.filter(
            user_id=user.id, status=VerificationStatus.APPROVED
        )
        user.is_verified_poster = other_approved.exists()
        user.is_student_verified = other_approved.exclude(approval_letter="").exists()
        user.save(update_fields=["is_verified_poster", "is_student_verified"])
        VerificationDecisionEvent.objects.create(
            application=application,
            actor=reviewer,
            action=VerificationDecisionAction.REVOKED,
            reason=reason,
        )
        if not user.is_verified_poster:
            for listing in Listing.objects.select_for_update().filter(
                poster_id=user.id,
                status__in=[ListingStatus.PENDING_REVIEW, ListingStatus.PUBLISHED],
            ):
                revoke_listing_media(listing)
                listing.status = ListingStatus.ARCHIVED
                listing.rejection_reason = "Verification eligibility revoked."
                listing.save(update_fields=["status", "rejection_reason", "updated_at"])
                findings = public_text_disclosure_findings(listing)
                ListingModerationEvent.objects.create(
                    listing=listing,
                    reviewer=reviewer,
                    action=ListingModerationAction.VERIFICATION_REVOKED,
                    checklist={},
                    finding_categories=sorted({item["category"] for item in findings}),
                    finding_fields=sorted({item["field"] for item in findings}),
                    content_fingerprint=public_text_fingerprint(listing),
                    override_reason=reason,
                )
                apply_moderation_hold(
                    listing,
                    reviewer=reviewer,
                    source=ModerationHoldSource.VERIFICATION_REVOKED,
                    reason=reason,
                )
        elif not user.is_student_verified:
            from apps.listings.services import apply_student_eligibility_loss_for_poster

            apply_student_eligibility_loss_for_poster(
                user,
                reviewer=reviewer,
                reason=reason or "Student verification revoked.",
            )
    return application
