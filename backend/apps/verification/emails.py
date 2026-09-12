from django.conf import settings
from django.core.mail import send_mail

from apps.verification.models import VerificationApplication, VerificationStatus


def send_verification_decision_email(application: VerificationApplication) -> None:
    user = application.user
    if application.status == VerificationStatus.APPROVED:
        subject = "Nestfind — verification approved"
        lines = [
            "Your poster verification has been approved.",
            "You now have the Verified Poster badge.",
        ]
        if user.is_student_verified:
            lines.append("You also have the Student Verified badge.")
        lines.append(
            "Listing submission will be available once the listings feature ships."
        )
    elif application.status == VerificationStatus.REJECTED:
        subject = "Nestfind — verification needs corrections"
        lines = [
            "Your poster verification was rejected.",
            "You may re-submit with corrected documents.",
        ]
        if application.notes:
            lines.append(f"Notes from review: {application.notes}")
    else:
        return

    send_mail(
        subject=subject,
        message="\n".join(lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )
