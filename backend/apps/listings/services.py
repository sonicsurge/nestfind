from django.utils import timezone

from apps.listings.models import Listing, ListingStatus, VerificationBadge


def snapshot_verification_badge(user) -> str:
    if getattr(user, "is_student_verified", False):
        return VerificationBadge.STUDENT_VERIFIED
    if getattr(user, "is_verified_poster", False):
        return VerificationBadge.VERIFIED_POSTER
    return VerificationBadge.NONE


def submit_listing(listing: Listing) -> Listing:
    if listing.status not in (ListingStatus.DRAFT, ListingStatus.REJECTED):
        raise ValueError("Only draft or rejected listings can be submitted.")
    listing.status = ListingStatus.PENDING_REVIEW
    listing.rejection_reason = ""
    listing.save(update_fields=["status", "rejection_reason", "updated_at"])
    return listing


def approve_listing(listing: Listing, *, reviewer) -> Listing:
    if listing.status != ListingStatus.PENDING_REVIEW:
        raise ValueError("Only pending listings can be approved.")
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
            "updated_at",
        ]
    )
    return listing


def reject_listing(listing: Listing, *, reviewer, reason: str) -> Listing:
    if listing.status != ListingStatus.PENDING_REVIEW:
        raise ValueError("Only pending listings can be rejected.")
    listing.status = ListingStatus.REJECTED
    listing.rejection_reason = reason.strip()
    listing.save(update_fields=["status", "rejection_reason", "updated_at"])
    return listing
