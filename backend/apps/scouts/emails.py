from django.conf import settings
from django.core.mail import send_mail

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief


def _send(subject: str, lines: list[str], recipients: list[str]) -> None:
    emails = [e for e in recipients if e]
    if not emails:
        return
    send_mail(
        subject=subject,
        message="\n".join(lines),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=emails,
        fail_silently=True,
    )


def send_brief_submitted_email(brief: ScoutBrief) -> None:
    admin_emails = list(
        User.objects.filter(role=Role.ADMIN, is_active=True).values_list(
            "email", flat=True
        )
    )
    staff_emails = list(
        User.objects.filter(is_staff=True, is_active=True)
        .exclude(email__in=admin_emails)
        .values_list("email", flat=True)
    )
    _send(
        "Nestfind — new scout brief submitted",
        [
            f"Client {brief.client.email} submitted a housing brief.",
            f"Budget: KSh {brief.budget_min_ksh}–{brief.budget_max_ksh}",
            f"Areas: {(brief.preferred_areas or '')[:180]}",
            f"Brief id: {brief.id}",
            "Assign a scout from the admin briefs queue.",
        ],
        admin_emails + staff_emails,
    )


def send_scout_assigned_email(brief: ScoutBrief) -> None:
    scout = brief.assigned_scout
    if not scout:
        return
    _send(
        "Nestfind — scout assigned to your brief",
        [
            "A Nestfind scout has been assigned to your housing brief.",
            f"Scout contact: {scout.email}",
            "Track progress from your dashboard.",
            "Our promise: you will never be asked to pay before a verified, "
            "accompanied viewing.",
        ],
        [brief.client.email],
    )
    _send(
        "Nestfind — new brief assigned to you",
        [
            f"You have been assigned brief {brief.id}.",
            f"Client: {brief.client.email}",
            f"Budget: KSh {brief.budget_min_ksh}–{brief.budget_max_ksh}",
            f"Areas: {brief.preferred_areas}",
            "Open your scout dashboard to add notes and advance stages.",
        ],
        [scout.email],
    )


def send_stage_advanced_email(brief: ScoutBrief, *, notes: str = "") -> None:
    # PR-9.46: fixed email body only — scout notes are never included in outbound
    # email to prevent free-text payment instructions reaching the client from the
    # Nestfind mail domain.  The `notes` parameter is accepted for call-site
    # compatibility but intentionally unused here.
    _ = notes  # noqa: F841 — kept for signature compatibility; never emailed
    _send(
        f"Nestfind — brief update: {brief.get_current_stage_display()}",
        [
            f"Your housing brief has been updated to stage: "
            f"{brief.get_current_stage_display()}.",
            "Open your Nestfind dashboard to see the latest details.",
            "Our promise: you will never be asked to pay before a verified, "
            "accompanied viewing.",
        ],
        [brief.client.email],
    )
