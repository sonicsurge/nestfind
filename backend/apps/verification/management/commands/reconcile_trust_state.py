from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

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
from apps.verification.models import VerificationApplication, VerificationStatus


class Command(BaseCommand):
    help = (
        "Report trust-state drift; --apply repairs user flags and quarantines "
        "ineligible pending/published listings using a named staff actor."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--actor-email")

    def handle(self, *args, **options):
        apply = options["apply"]
        actor = None
        if apply:
            email = (options.get("actor_email") or "").strip()
            if not email:
                raise CommandError("--apply requires --actor-email for the audit trail.")
            try:
                actor = User.objects.get(email=email, is_staff=True)
            except User.DoesNotExist as exc:
                raise CommandError("--actor-email must identify a staff user.") from exc

        flag_repairs = 0
        listing_repairs = 0
        for user in User.objects.filter(role="poster").iterator():
            approved = VerificationApplication.objects.filter(
                user_id=user.id, status=VerificationStatus.APPROVED
            )
            expected_poster = approved.exists()
            expected_student = approved.exclude(approval_letter="").exists()
            if (
                user.is_verified_poster == expected_poster
                and user.is_student_verified == expected_student
            ):
                continue
            flag_repairs += 1
            self.stdout.write(
                f"flag drift user={user.id}: poster={user.is_verified_poster}->{expected_poster}; "
                f"student={user.is_student_verified}->{expected_student}"
            )
            if apply:
                user.is_verified_poster = expected_poster
                user.is_student_verified = expected_student
                user.save(update_fields=["is_verified_poster", "is_student_verified"])

        unsafe_listings = Listing.objects.filter(
            status__in=[ListingStatus.PENDING_REVIEW, ListingStatus.PUBLISHED],
            poster__is_verified_poster=False,
        ).select_related("poster")
        for listing in unsafe_listings.iterator():
            listing_repairs += 1
            self.stdout.write(
                f"listing drift listing={listing.id}: {listing.status}->archived "
                f"(poster={listing.poster_id})"
            )
            if apply:
                with transaction.atomic():
                    locked = Listing.objects.select_for_update().get(pk=listing.pk)
                    if locked.status not in (
                        ListingStatus.PENDING_REVIEW,
                        ListingStatus.PUBLISHED,
                    ) or locked.poster.is_verified_poster:
                        continue
                    revoke_listing_media(locked)
                    locked.status = ListingStatus.ARCHIVED
                    locked.rejection_reason = "Trust-state reconciliation quarantined this listing."
                    locked.save(update_fields=["status", "rejection_reason", "updated_at"])
                    findings = public_text_disclosure_findings(locked)
                    ListingModerationEvent.objects.create(
                        listing=locked,
                        reviewer=actor,
                        action=ListingModerationAction.VERIFICATION_REVOKED,
                        checklist={},
                        finding_categories=sorted({item["category"] for item in findings}),
                        finding_fields=sorted({item["field"] for item in findings}),
                        content_fingerprint=public_text_fingerprint(locked),
                        override_reason="Trust-state reconciliation",
                    )
                    apply_moderation_hold(
                        locked,
                        reviewer=actor,
                        source=ModerationHoldSource.TRUST_RECONCILIATION,
                        reason="Trust-state reconciliation",
                    )

        mode = "applied" if apply else "dry-run"
        self.stdout.write(
            self.style.SUCCESS(
                f"{mode}: user flag drift={flag_repairs}; listing quarantine drift={listing_repairs}"
            )
        )
