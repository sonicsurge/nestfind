from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.lifecycle.models import BlobDeletionEvent
from apps.lifecycle.services import (
    _queue_field,
    alert_and_redact_dead_letters,
    expire_orphan_inventories,
    expire_retained_evidence,
    retry_due_deletions,
    user_is_held,
)
from apps.verification.models import VerificationApplication, VerificationStatus


class Command(BaseCommand):
    help = "Bounded idempotent expiry/retry job for SEC-11 / PR-9.23 lifecycle controls."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)

    def handle(self, *args, **options):
        limit = max(1, min(options["limit"], 1000))
        now = timezone.now()
        expired_files = 0
        # Terminal verification documents are retained 90 days unless an active hold blocks purge.
        applications = (
            VerificationApplication.objects.filter(
                status__in=[
                    VerificationStatus.APPROVED,
                    VerificationStatus.REJECTED,
                    VerificationStatus.REVOKED,
                ],
                reviewed_at__lte=now - timedelta(days=90),
            )
            .select_related("user")
            .order_by("reviewed_at", "id")[:limit]
        )
        for application in applications:
            if user_is_held(application.user_id):
                continue
            changed = []
            for field in ("id_front", "id_back", "selfie", "approval_letter"):
                if getattr(application, field):
                    _queue_field(
                        application, field, "private", "verification_retention_expiry"
                    )
                    setattr(application, field, "")
                    changed.append(field)
            if changed:
                application.save(update_fields=[*changed, "updated_at"])
                expired_files += len(changed)
        retries = retry_due_deletions(limit=limit)
        dead_letter_stats = alert_and_redact_dead_letters(now=now)
        orphan_expired = expire_orphan_inventories(now=now)
        # This privileged job is the only expiry path for immutable deletion evidence.
        evidence_cutoff = now - timedelta(days=365 * 2)
        expired_evidence, _ = BlobDeletionEvent.objects.filter(
            created_at__lt=evidence_cutoff
        ).delete()
        retained_expired = expire_retained_evidence(now=now)
        self.stdout.write(
            self.style.SUCCESS(
                "verification_blobs_queued={queued}; deletions_completed={retries}; "
                "dead_letter_alerted={alerted}; dead_letter_redacted={redacted}; "
                "orphan_inventories_expired={orphans}; deletion_events_expired={evidence}; "
                "retained_evidence_expired={retained}".format(
                    queued=expired_files,
                    retries=retries,
                    alerted=dead_letter_stats["alerted"],
                    redacted=dead_letter_stats["redacted"],
                    orphans=orphan_expired,
                    evidence=expired_evidence,
                    retained=retained_expired,
                )
            )
        )
