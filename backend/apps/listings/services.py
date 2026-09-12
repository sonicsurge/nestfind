import math
import uuid
from decimal import ROUND_FLOOR, Decimal, InvalidOperation

from django.db.models import QuerySet
from django.utils import timezone

from apps.listings.models import (
    Listing,
    ListingStatus,
    ListingVisibility,
    Report,
    ReportStatus,
    VerificationBadge,
)
from apps.universities.models import University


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


def resolve_report(
    report: Report, *, reviewer, status: str
) -> Report:
    if status not in (ReportStatus.RESOLVED, ReportStatus.DISMISSED):
        raise ValueError("Status must be resolved or dismissed.")
    if report.status != ReportStatus.OPEN:
        raise ValueError("Only open reports can be resolved or dismissed.")
    report.status = status
    report.resolved_by = reviewer
    report.save(update_fields=["status", "resolved_by"])
    return report


def haversine_km(
    lat1: float, lng1: float, lat2: float, lng2: float
) -> float:
    """Great-circle distance between two WGS84 points in kilometres."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlmb / 2) ** 2
    )
    return 2 * r * math.asin(math.sqrt(a))


def _parse_bool(raw: str | None) -> bool | None:
    if raw is None or raw == "":
        return None
    lowered = raw.strip().lower()
    if lowered in ("1", "true", "yes"):
        return True
    if lowered in ("0", "false", "no"):
        return False
    return None


def _parse_int(raw: str | None) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _parse_decimal(raw: str | None) -> Decimal | None:
    if raw is None or raw == "":
        return None
    try:
        return Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        return None


def filter_public_listings(qs: QuerySet[Listing], params) -> QuerySet[Listing]:
    """Apply public browse filters from query params onto a published listings QS."""
    mode = (params.get("mode") or "").strip().lower()
    if mode == "student":
        qs = qs.filter(
            visibility__in=[ListingVisibility.STUDENT, ListingVisibility.BOTH]
        )
    elif mode == "general":
        qs = qs.filter(
            visibility__in=[ListingVisibility.GENERAL, ListingVisibility.BOTH]
        )

    university_id = params.get("university_id")
    if university_id:
        qs = qs.filter(university_id=university_id)

    location = (params.get("location") or "").strip()
    if location:
        qs = qs.filter(location_text__icontains=location)

    budget_min = _parse_int(params.get("budget_min"))
    if budget_min is not None:
        qs = qs.filter(rent_ksh__gte=budget_min)

    budget_max = _parse_int(params.get("budget_max"))
    if budget_max is not None:
        qs = qs.filter(rent_ksh__lte=budget_max)

    property_type = params.get("property_type")
    if property_type:
        try:
            uuid.UUID(str(property_type))
            qs = qs.filter(property_type_id=property_type)
        except (TypeError, ValueError):
            qs = qs.filter(property_type__slug=property_type)

    bedrooms = _parse_int(params.get("bedrooms"))
    if bedrooms is not None:
        qs = qs.filter(bedrooms=bedrooms)

    furnished = _parse_bool(params.get("furnished"))
    if furnished is not None:
        qs = qs.filter(is_furnished=furnished)

    utilities = params.getlist("utilities") if hasattr(params, "getlist") else []
    if not utilities:
        single = params.get("utilities")
        if single:
            utilities = [single]
    for key in utilities:
        key = (key or "").strip()
        if key:
            qs = qs.filter(**{f"utilities__{key}": True})

    badge = (params.get("verification_badge") or "").strip()
    if badge:
        qs = qs.filter(verification_badge=badge)

    max_distance_km = _parse_decimal(params.get("max_distance_km"))
    if max_distance_km is not None and max_distance_km >= 0:
        origin_lat = None
        origin_lng = None
        if university_id:
            try:
                uni = University.objects.get(pk=university_id)
                if uni.campus_lat is not None and uni.campus_lng is not None:
                    origin_lat = float(uni.campus_lat)
                    origin_lng = float(uni.campus_lng)
            except (University.DoesNotExist, TypeError, ValueError):
                pass
        if origin_lat is not None and origin_lng is not None:
            matching_ids = []
            candidates = (
                qs.filter(lat__isnull=False, lng__isnull=False)
                .values_list("id", "lat", "lng")
            )
            for listing_id, lat, lng in candidates:
                dist = haversine_km(
                    origin_lat,
                    origin_lng,
                    float(lat),
                    float(lng),
                )
                if dist <= float(max_distance_km):
                    matching_ids.append(listing_id)
            qs = qs.filter(id__in=matching_ids)

    return qs


def paginate_queryset(qs: QuerySet, params, *, default_page_size: int = 20):
    page = _parse_int(params.get("page")) or 1
    page_size = _parse_int(params.get("page_size")) or default_page_size
    page = max(page, 1)
    page_size = min(max(page_size, 1), 100)
    total = qs.count()
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "count": total,
        "page": page,
        "page_size": page_size,
        "results": list(qs[start:end]),
    }


# ~400 m latitude step; longitude uses the same grid for deterministic public pins.
_PIN_GRID_DEG = Decimal("0.0036")


def contact_allowed(user, listing: Listing) -> bool:
    """ADR-004 (amended): any authenticated user may load contact."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    return True


def exact_pin_allowed(user, listing: Listing) -> bool:
    """ADR-004: exact public pin when viewing scheduled | poster | staff."""
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if getattr(user, "is_staff", False):
        return True
    if listing.poster_id == getattr(user, "id", None):
        return True
    if listing.viewing_scheduled_at is not None:
        return True
    return False


def move_in_total(listing: Listing) -> int:
    return (
        int(listing.rent_ksh)
        + int(listing.deposit_ksh or 0)
        + int(listing.advance_ksh or 0)
    )


def _snap_to_grid(value: Decimal) -> Decimal:
    step = _PIN_GRID_DEG
    cells = (value / step).to_integral_value(rounding=ROUND_FLOOR)
    return (cells * step) + (step / 2)


def fuzz_coordinates(lat: Decimal, lng: Decimal) -> tuple[Decimal, Decimal]:
    """Deterministic ~400 m grid snap for public approximate pins."""
    return _snap_to_grid(Decimal(lat)), _snap_to_grid(Decimal(lng))


def public_pin_payload(listing: Listing, viewer) -> dict:
    """
    Public map payload. Exact coords only when exact_pin_allowed passes.
    Poster/staff always unlock; seekers with viewing_scheduled_at get exact;
    others get fuzzed approximate pins.
    """
    if listing.lat is None or listing.lng is None:
        return {"lat": None, "lng": None, "pin_precision": "none"}

    if exact_pin_allowed(viewer, listing):
        return {
            "lat": listing.lat,
            "lng": listing.lng,
            "pin_precision": "exact",
        }

    fuzzed_lat, fuzzed_lng = fuzz_coordinates(listing.lat, listing.lng)
    return {
        "lat": fuzzed_lat,
        "lng": fuzzed_lng,
        "pin_precision": "approximate",
    }
