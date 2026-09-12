from django.utils import timezone

from apps.verification.emails import send_verification_decision_email
from apps.verification.models import VerificationApplication, VerificationStatus


def approve_application(application: VerificationApplication, *, reviewer) -> None:
    if application.status != VerificationStatus.PENDING:
        return
    user = application.user
    user.is_verified_poster = True
    if application.approval_letter:
        user.is_student_verified = True
    user.save(update_fields=["is_verified_poster", "is_student_verified"])

    application.status = VerificationStatus.APPROVED
    application.reviewed_by = reviewer
    application.reviewed_at = timezone.now()
    application.save(
        update_fields=["status", "reviewed_by", "reviewed_at", "updated_at"]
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
