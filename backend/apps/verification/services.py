import uuid

from django.utils import timezone

from apps.verification.emails import send_verification_decision_email
from apps.verification.models import (
    MANUAL_REVIEW_ATTESTATION_KEYS,
    VerificationApplication,
    VerificationAssuranceLevel,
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
) -> None:
    if application.status != VerificationStatus.PENDING:
        return
    if set(attestation) != set(MANUAL_REVIEW_ATTESTATION_KEYS) or not all(
        attestation.get(key) is True for key in MANUAL_REVIEW_ATTESTATION_KEYS
    ):
        raise ValueError("Complete every manual identity-review attestation item.")
    user = application.user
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
    send_verification_decision_email(application)


def reject_application(
    application: VerificationApplication, *, reviewer, notes: str
) -> None:
    if application.status != VerificationStatus.PENDING:
        return
    application.status = VerificationStatus.REJECTED
    application.notes = notes.strip()
    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.save(
        update_fields=["status", "notes", "reviewed_by", "reviewed_at", "updated_at"]
    )
    send_verification_decision_email(application)
