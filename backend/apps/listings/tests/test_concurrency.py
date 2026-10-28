from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.db import close_old_connections

from apps.accounts.models import Role, User
from apps.listings.models import (
    Listing,
    ListingModerationEvent,
    ListingStatus,
    PropertyType,
)
from apps.listings.services import approve_listing, reject_listing

CHECKLIST = {
    "photos_match_description": True,
    "rent_plausible": True,
    "location_matches_area": True,
    "visibility_correct": True,
}


@pytest.mark.django_db(transaction=True)
def test_concurrent_listing_decisions_create_one_terminal_event():
    poster = User.objects.create_user(
        email="listing-concurrent@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
    )
    reviewer_one = User.objects.create_superuser(
        email="listing-reviewer-one@example.com", password="StrongPass123!"
    )
    reviewer_two = User.objects.create_superuser(
        email="listing-reviewer-two@example.com", password="StrongPass123!"
    )
    property_type = PropertyType.objects.create(
        name="Concurrent type", slug="concurrent-type", is_system=True
    )
    listing = Listing.objects.create(
        poster=poster,
        title="Concurrent listing",
        property_type=property_type,
        rent_ksh=10000,
        location_text="Synthetic",
        status=ListingStatus.PENDING_REVIEW,
    )
    barrier = Barrier(2)

    def decide(kind: str, reviewer):
        close_old_connections()
        try:
            local = Listing.objects.get(pk=listing.pk)
            barrier.wait(timeout=10)
            try:
                if kind == "approve":
                    approve_listing(local, reviewer=reviewer, checklist=CHECKLIST)
                else:
                    reject_listing(local, reviewer=reviewer, reason="Synthetic rejection")
            except ValueError:
                pass
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(
            pool.map(
                lambda args: decide(*args),
                (("approve", reviewer_one), ("reject", reviewer_two)),
            )
        )

    listing.refresh_from_db()
    assert listing.status in (ListingStatus.PUBLISHED, ListingStatus.REJECTED)
    assert ListingModerationEvent.objects.filter(listing=listing).count() == 1
