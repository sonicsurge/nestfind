from datetime import timedelta

import pytest
from django.contrib import admin
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import Role, User
from apps.listings.models import (
    GrantParty,
    Listing,
    ListingDisclosureAccessEvent,
    ListingDisclosureGrant,
    ListingStatus,
    ListingVisibility,
    PropertyType,
    Report,
    ReportReason,
    ReportStatus,
    VerificationBadge,
)
from apps.scouts.models import ScoutBrief, ScoutStage
from apps.universities.models import University


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    original_rates = dict(SimpleRateThrottle.THROTTLE_RATES)
    yield
    cache.clear()
    SimpleRateThrottle.THROTTLE_RATES = original_rates


def _set_throttle_rates(settings, **rates):
    """Lower scoped rates for tests; DRF caches rates on SimpleRateThrottle."""
    merged = {
        **settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {}),
        **rates,
    }
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": merged,
    }
    api_settings.reload()
    SimpleRateThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES


def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
        phone="+254700000001",
    )


@pytest.fixture
def poster(db):
    return User.objects.create_user(
        email="browse.poster@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
        is_verified_poster=True,
        phone="+254711111111",
    )


@pytest.fixture
def property_type(db):
    return PropertyType.objects.create(name="Bedsitter", slug="bedsitter", is_system=True)


@pytest.fixture
def university(db):
    return University.objects.create(
        name="University of Nairobi",
        slug="uon-browse",
        campus_lat="-1.2795",
        campus_lng="36.8163",
    )


def _publish(
    poster,
    property_type,
    *,
    title="Near campus bedsitter",
    rent_ksh=12000,
    bedrooms=0,
    is_furnished=True,
    utilities=None,
    location_text="Nairobi CBD",
    lat="-1.2800",
    lng="36.8170",
    visibility=ListingVisibility.BOTH,
    university=None,
    verification_badge=VerificationBadge.VERIFIED_POSTER,
    student_eligible_override=None,
    student_eligibility_reason="",
):
    eligibility = {}
    if visibility in (ListingVisibility.STUDENT, ListingVisibility.BOTH):
        # Tests that bypass the approve service still need Trust §4.3 eligibility.
        mark = (
            True
            if student_eligible_override is None
            else bool(student_eligible_override)
        )
        eligibility = {
            "student_eligible_override": mark,
            "student_eligibility_reason": (
                student_eligibility_reason
                or (
                    "Synthetic test mark for student browse eligibility."
                    if mark
                    else ""
                )
            ),
        }
    return Listing.objects.create(
        poster=poster,
        title=title,
        description="A demo listing",
        property_type=property_type,
        rent_ksh=rent_ksh,
        bedrooms=bedrooms,
        is_furnished=is_furnished,
        utilities=utilities or {"wifi": True, "water": True},
        location_text=location_text,
        lat=lat,
        lng=lng,
        visibility=visibility,
        university=university,
        verification_badge=verification_badge,
        status=ListingStatus.PUBLISHED,
        **eligibility,
    )


@pytest.mark.django_db
class TestPublicBrowseFilters:
    def test_rejects_unknown_or_malformed_filters(self, api_client):
        assert api_client.get(
            reverse("public-listings-list"), {"unexpected": "value"}
        ).status_code == status.HTTP_400_BAD_REQUEST
        assert api_client.get(
            reverse("public-listings-list"), {"university_id": "not-a-uuid"}
        ).status_code == status.HTTP_400_BAD_REQUEST

    def test_mode_and_budget_filters(
        self, api_client, poster, property_type, university
    ):
        student = _publish(
            poster,
            property_type,
            title="Student only",
            rent_ksh=8000,
            visibility=ListingVisibility.STUDENT,
            university=university,
        )
        general = _publish(
            poster,
            property_type,
            title="General only",
            rent_ksh=25000,
            visibility=ListingVisibility.GENERAL,
            location_text="Westlands",
            lat=None,
            lng=None,
        )
        both = _publish(
            poster,
            property_type,
            title="Both modes",
            rent_ksh=15000,
            visibility=ListingVisibility.BOTH,
            university=university,
        )

        student_res = api_client.get(
            reverse("public-listings-list"),
            {"mode": "student", "budget_max": 20000},
        )
        assert student_res.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in student_res.data["results"]}
        assert str(student.id) in ids
        assert str(both.id) in ids
        assert str(general.id) not in ids

        general_res = api_client.get(
            reverse("public-listings-list"),
            {"mode": "general", "location": "Westlands"},
        )
        gids = {row["id"] for row in general_res.data["results"]}
        assert str(general.id) in gids
        assert str(student.id) not in gids

    def test_university_furnished_utilities_badge(
        self, api_client, poster, property_type, university
    ):
        match = _publish(
            poster,
            property_type,
            university=university,
            is_furnished=True,
            utilities={"wifi": True, "power": True},
            verification_badge=VerificationBadge.VERIFIED_POSTER,
            bedrooms=1,
        )
        _publish(
            poster,
            property_type,
            title="No wifi",
            university=university,
            utilities={"wifi": False},
            is_furnished=False,
            bedrooms=2,
        )

        response = api_client.get(
            reverse("public-listings-list"),
            {
                "university_id": str(university.id),
                "furnished": "true",
                "utilities": "wifi",
                "verification_badge": "verified_poster",
                "bedrooms": 1,
                "property_type": "bedsitter",
            },
        )
        assert response.status_code == status.HTTP_200_OK
        ids = [row["id"] for row in response.data["results"]]
        assert ids == [str(match.id)]

    def test_max_distance_km(self, api_client, poster, property_type, university):
        near = _publish(
            poster,
            property_type,
            title="Near",
            university=university,
            lat="-1.2800",
            lng="36.8170",
        )
        far = _publish(
            poster,
            property_type,
            title="Far",
            university=university,
            lat="-1.1000",
            lng="37.0100",
        )
        no_pin = _publish(
            poster,
            property_type,
            title="No pin",
            university=university,
            lat=None,
            lng=None,
        )

        response = api_client.get(
            reverse("public-listings-list"),
            {
                "university_id": str(university.id),
                "max_distance_km": "5",
            },
        )
        ids = {row["id"] for row in response.data["results"]}
        assert str(near.id) in ids
        assert str(far.id) not in ids
        assert str(no_pin.id) not in ids

    def test_distance_filter_cannot_distinguish_same_approx_cell(
        self, api_client, poster, property_type, university
    ):
        from decimal import Decimal

        from apps.listings.services import fuzz_coordinates

        # Two exact points inside one ~400 m public approximate cell.
        a_lat, a_lng = Decimal("-1.28140"), Decimal("36.81380")
        b_lat, b_lng = Decimal("-1.27820"), Decimal("36.81700")
        assert fuzz_coordinates(a_lat, a_lng) == fuzz_coordinates(b_lat, b_lng)
        assert (a_lat, a_lng) != (b_lat, b_lng)

        first = _publish(
            poster,
            property_type,
            title="Cell A",
            university=university,
            lat=str(a_lat),
            lng=str(a_lng),
        )
        second = _publish(
            poster,
            property_type,
            title="Cell B",
            university=university,
            lat=str(b_lat),
            lng=str(b_lng),
        )

        for threshold in ("0.1", "0.5", "1", "2", "5", "10"):
            response = api_client.get(
                reverse("public-listings-list"),
                {
                    "university_id": str(university.id),
                    "max_distance_km": threshold,
                },
            )
            assert response.status_code == status.HTTP_200_OK
            ids = {row["id"] for row in response.data["results"]}
            assert (str(first.id) in ids) == (str(second.id) in ids)


@pytest.mark.django_db
class TestContactAndReport:
    def test_anon_cannot_see_contact(
        self, api_client, poster, property_type, university
    ):
        listing = _publish(poster, property_type, university=university)
        detail = api_client.get(
            reverse("public-listings-detail", kwargs={"listing_id": listing.id})
        )
        assert detail.status_code == status.HTTP_200_OK
        assert "phone" not in detail.data
        assert "email" not in detail.data
        assert "caretaker_phone" not in detail.data
        assert detail.data["pin_precision"] == "approximate"

        contact = api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        )
        assert contact.status_code == status.HTTP_401_UNAUTHORIZED

    def test_unrelated_seeker_cannot_get_contact_pin_stays_approximate(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(poster, property_type, university=university)
        assert listing.viewing_scheduled_at is None
        _auth_as(api_client, seeker)
        contact = api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        )
        assert contact.status_code == status.HTTP_403_FORBIDDEN
        assert ListingDisclosureAccessEvent.objects.filter(
            listing=listing, actor=seeker, decision="denied"
        ).exists()
        detail = api_client.get(
            reverse("public-listings-detail", kwargs={"listing_id": listing.id})
        )
        assert detail.data["pin_precision"] == "approximate"
        assert str(detail.data["lat"]) != str(listing.lat)

    def test_scheduled_viewing_without_grant_does_not_unlock_pin_or_contact(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(
            poster,
            property_type,
            university=university,
        )
        listing.deposit_ksh = 10000
        listing.advance_ksh = None
        listing.caretaker_name = "Joseph"
        listing.caretaker_phone = "+254700999888"
        listing.viewing_scheduled_at = timezone.now()
        listing.save()

        _auth_as(api_client, seeker)
        contact = api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        )
        assert contact.status_code == status.HTTP_403_FORBIDDEN

        detail = api_client.get(
            reverse("public-listings-detail", kwargs={"listing_id": listing.id})
        )
        assert detail.data["pin_precision"] == "approximate"
        assert float(detail.data["lat"]) != float(listing.lat)
        assert float(detail.data["lng"]) != float(listing.lng)
        assert detail.data["move_in_total"] == 22000
        assert detail.data["deposit_ksh"] == 10000
        assert detail.data["advance_ksh"] is None

    def test_active_grant_allows_named_seeker_and_scout_only(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(poster, property_type, university=university)
        staff = User.objects.create_user(
            email="grant.staff@example.com",
            password="StrongPass123!",
            role=Role.ADMIN,
            is_staff=True,
        )
        scout = User.objects.create_user(
            email="grant.scout@example.com",
            password="StrongPass123!",
            role=Role.SCOUT,
        )
        grant = ListingDisclosureGrant.objects.create(
            listing=listing,
            seeker=seeker,
            assigned_scout=scout,
            issued_by=staff,
            scheduled_for=timezone.now(),
            expires_at=timezone.now() + timedelta(days=7),
        )
        ListingDisclosureGrant.objects.create(listing=listing, seeker=seeker, assigned_scout=scout, issued_by=staff, scheduled_for=timezone.now(), expires_at=timezone.now() + timedelta(days=7), party=GrantParty.SCOUT, pair_id=grant.pair_id)
        # ADR-004: a scout-held grant needs a current brief assignment for the seeker.
        ScoutBrief.objects.create(
            client=seeker, assigned_scout=scout, budget_min_ksh=1, budget_max_ksh=2,
            preferred_areas="x", current_stage=ScoutStage.SCOUTING,
        )
        _auth_as(api_client, seeker)
        contact = api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        )
        assert contact.status_code == status.HTTP_200_OK
        assert contact.data["access_expires_at"]
        event = ListingDisclosureAccessEvent.objects.get(
            listing=listing, actor=seeker, decision="served"
        )
        assert event.grant_id == grant.id
        assert not hasattr(event, "phone")

        _auth_as(api_client, scout)
        assert api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        ).status_code == status.HTTP_200_OK

    def test_scout_row_needs_brief_assignment_even_when_not_revoked(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(poster, property_type, university=university)
        staff = User.objects.create_user(
            email="nobrief.staff@example.com", password="StrongPass123!", role=Role.ADMIN, is_staff=True
        )
        scout = User.objects.create_user(
            email="nobrief.scout@example.com", password="StrongPass123!", role=Role.SCOUT
        )
        row = ListingDisclosureGrant.objects.create(
            listing=listing, seeker=seeker, assigned_scout=scout, issued_by=staff,
            scheduled_for=timezone.now(), expires_at=timezone.now() + timedelta(days=7),
            party=GrantParty.SCOUT,
        )
        _auth_as(api_client, scout)
        url = reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        assert api_client.get(url).status_code == status.HTTP_403_FORBIDDEN
        row.refresh_from_db()
        assert row.revoked_at is None
        ScoutBrief.objects.create(
            client=seeker, assigned_scout=scout, budget_min_ksh=1, budget_max_ksh=2,
            preferred_areas="x", current_stage=ScoutStage.SCOUTING,
        )
        assert api_client.get(url).status_code == status.HTTP_200_OK

    def test_expired_or_revoked_grant_fails_closed(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(poster, property_type, university=university)
        staff = User.objects.create_user(
            email="expired.staff@example.com", password="StrongPass123!", role=Role.ADMIN, is_staff=True
        )
        scout = User.objects.create_user(
            email="expired.scout@example.com", password="StrongPass123!", role=Role.SCOUT
        )
        ListingDisclosureGrant.objects.create(
            listing=listing, seeker=seeker, assigned_scout=scout, issued_by=staff,
            scheduled_for=timezone.now(), expires_at=timezone.now() - timedelta(seconds=1),
        )
        _auth_as(api_client, seeker)
        assert api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        ).status_code == status.HTTP_403_FORBIDDEN

    def test_poster_gets_contact_without_unlock(
        self, api_client, poster, property_type, university
    ):
        listing = _publish(poster, property_type, university=university)
        _auth_as(api_client, poster)
        contact = api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        )
        assert contact.status_code == status.HTTP_200_OK

    def test_staff_gets_contact_without_unlock(
        self, api_client, poster, property_type, university
    ):
        listing = _publish(poster, property_type, university=university)
        staff = User.objects.create_user(
            email="staff@example.com",
            password="StrongPass123!",
            role=Role.ADMIN,
            is_staff=True,
        )
        _auth_as(api_client, staff)
        contact = api_client.get(
            reverse("public-listings-contact", kwargs={"listing_id": listing.id})
        )
        assert contact.status_code == status.HTTP_200_OK
        detail = api_client.get(
            reverse("public-listings-detail", kwargs={"listing_id": listing.id})
        )
        assert detail.data["pin_precision"] == "exact"

    def test_move_in_total_null_components(
        self, api_client, poster, property_type, university
    ):
        listing = _publish(poster, property_type, university=university)
        listing.rent_ksh = 15000
        listing.deposit_ksh = None
        listing.advance_ksh = 5000
        listing.save()
        detail = api_client.get(
            reverse("public-listings-detail", kwargs={"listing_id": listing.id})
        )
        assert detail.data["move_in_total"] == 20000

    def test_report_creates_open_row_for_admin(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(poster, property_type, university=university)
        _auth_as(api_client, seeker)
        response = api_client.post(
            reverse("public-listings-report", kwargs={"listing_id": listing.id}),
            {
                "reason": ReportReason.PAY_BEFORE_VIEWING,
                "details": "Asked for deposit before viewing",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["reason"] == ReportReason.PAY_BEFORE_VIEWING
        assert response.data["status"] == ReportStatus.OPEN

        report = Report.objects.get(pk=response.data["id"])
        assert report.listing_id == listing.id
        assert report.reporter_id == seeker.id
        assert Report in admin.site._registry
        assert Report.objects.filter(status=ReportStatus.OPEN).count() == 1

    def test_report_requires_auth_and_valid_reason(
        self, api_client, poster, property_type, university, seeker
    ):
        listing = _publish(poster, property_type, university=university)
        anon = api_client.post(
            reverse("public-listings-report", kwargs={"listing_id": listing.id}),
            {"reason": ReportReason.FAKE_LISTING},
            format="json",
        )
        assert anon.status_code == status.HTTP_401_UNAUTHORIZED

        _auth_as(api_client, seeker)
        bad = api_client.post(
            reverse("public-listings-report", kwargs={"listing_id": listing.id}),
            {"reason": "not_a_reason"},
            format="json",
        )
        assert bad.status_code == status.HTTP_400_BAD_REQUEST

    def test_report_returns_429_after_threshold(
        self, api_client, poster, property_type, university, seeker, settings
    ):
        _set_throttle_rates(settings, report="2/min")
        listing = _publish(poster, property_type, university=university)
        _auth_as(api_client, seeker)
        url = reverse("public-listings-report", kwargs={"listing_id": listing.id})
        payload = {"reason": ReportReason.FAKE_LISTING, "details": "spam"}
        assert (
            api_client.post(url, payload, format="json").status_code
            == status.HTTP_201_CREATED
        )
        assert (
            api_client.post(url, payload, format="json").status_code
            == status.HTTP_201_CREATED
        )
        third = api_client.post(url, payload, format="json")
        assert third.status_code == status.HTTP_429_TOO_MANY_REQUESTS
