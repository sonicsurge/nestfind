import pytest

from apps.accounts.models import Role, User
from apps.listings.models import Listing, ListingStatus, PropertyType
from apps.listings.services import exact_pin_allowed


@pytest.mark.django_db
def test_exact_pin_requires_active_disclosure_grant():
    poster = User.objects.create_user(email="poster-wave3@example.com", password="StrongPass123!", role=Role.POSTER, poster_type="landlord")
    seeker = User.objects.create_user(email="seeker-wave3@example.com", password="StrongPass123!", role=Role.SEEKER)
    kind = PropertyType.objects.create(name="Wave 3 kind", slug="wave-3-kind")
    listing = Listing.objects.create(poster=poster, property_type=kind, title="Home", rent_ksh=1, location_text="Nairobi", status=ListingStatus.PUBLISHED, lat="-1.2", lng="36.8")
    assert exact_pin_allowed(seeker, listing) is False
