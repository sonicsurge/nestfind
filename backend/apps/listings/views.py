from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.listings.models import (
    Listing,
    ListingStatus,
    PropertyType,
    Report,
    ReportStatus,
)
from apps.listings.permissions import IsPoster, IsVerifiedPoster
from apps.listings.serializers import (
    ListingContactSerializer,
    ListingPhotoSerializer,
    ListingPhotoUploadSerializer,
    ListingRejectSerializer,
    ListingSerializer,
    ListingWriteSerializer,
    PropertyTypeSerializer,
    PublicListingSerializer,
    ReportCreateSerializer,
    ReportResolveSerializer,
    ReportSerializer,
)
from apps.listings.services import (
    approve_listing,
    cancel_listing_edit,
    filter_public_listings,
    paginate_queryset,
    reject_listing,
    resolve_report,
    submit_listing,
)


def serialize_listing(listing: Listing, request) -> dict:
    return ListingSerializer(listing, context={"request": request}).data


def serialize_public_listing(listing: Listing, request) -> dict:
    return PublicListingSerializer(listing, context={"request": request}).data


def _get_published_listing(listing_id: str) -> Listing | None:
    try:
        return (
            Listing.objects.filter(status=ListingStatus.PUBLISHED)
            .select_related("property_type", "university", "poster")
            .prefetch_related("photos")
            .get(pk=listing_id)
        )
    except Listing.DoesNotExist:
        return None


class PropertyTypeListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        qs = PropertyType.objects.all().order_by("name")
        return Response(PropertyTypeSerializer(qs, many=True).data)


class PublicListingListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        qs = (
            Listing.objects.filter(status=ListingStatus.PUBLISHED)
            .select_related("property_type", "university", "poster")
            .prefetch_related("photos")
        )
        qs = filter_public_listings(qs, request.query_params)
        page = paginate_queryset(qs, request.query_params)
        return Response(
            {
                "count": page["count"],
                "page": page["page"],
                "page_size": page["page_size"],
                "results": PublicListingSerializer(
                    page["results"], many=True, context={"request": request}
                ).data,
            }
        )


class PublicListingDetailView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, listing_id):
        listing = _get_published_listing(listing_id)
        if listing is None:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(serialize_public_listing(listing, request))


class PublicListingContactView(APIView):
    """Contact (ADR-004 amended): any authenticated user; anon → 401."""

    permission_classes = [IsAuthenticated]

    def get(self, request, listing_id):
        listing = _get_published_listing(listing_id)
        if listing is None:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        poster = listing.poster
        payload = {
            "phone": poster.phone or "",
            "email": poster.email,
        }
        if (listing.caretaker_name or "").strip() or (
            listing.caretaker_phone or ""
        ).strip():
            payload["caretaker_name"] = listing.caretaker_name or ""
            payload["caretaker_phone"] = listing.caretaker_phone or ""
        return Response(ListingContactSerializer(payload).data)


class PublicListingReportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "report"

    def post(self, request, listing_id):
        listing = _get_published_listing(listing_id)
        if listing is None:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ReportCreateSerializer(
            data=request.data,
            context={"request": request, "listing": listing},
        )
        serializer.is_valid(raise_exception=True)
        report = serializer.save()
        return Response(
            ReportSerializer(report).data,
            status=status.HTTP_201_CREATED,
        )


class PosterListingListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsPoster]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self, request):
        qs = (
            Listing.objects.filter(poster=request.user)
            .select_related("property_type", "university")
            .prefetch_related("photos")
        )
        return Response(
            ListingSerializer(qs, many=True, context={"request": request}).data
        )

    def post(self, request):
        serializer = ListingWriteSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        listing = serializer.save()
        listing = (
            Listing.objects.select_related("property_type", "university")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        return Response(
            serialize_listing(listing, request),
            status=status.HTTP_201_CREATED,
        )


class PosterListingDetailView(APIView):
    permission_classes = [IsAuthenticated, IsPoster]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def _get_owned(self, request, listing_id) -> Listing | None:
        try:
            return (
                Listing.objects.filter(poster=request.user)
                .select_related("property_type", "university")
                .prefetch_related("photos")
                .get(pk=listing_id)
            )
        except Listing.DoesNotExist:
            return None

    def get(self, request, listing_id):
        listing = self._get_owned(request, listing_id)
        if listing is None:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(serialize_listing(listing, request))

    def patch(self, request, listing_id):
        listing = self._get_owned(request, listing_id)
        if listing is None:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ListingWriteSerializer(
            listing,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        listing = serializer.save()
        listing = (
            Listing.objects.select_related("property_type", "university")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        return Response(serialize_listing(listing, request))


class PosterListingPhotoView(APIView):
    permission_classes = [IsAuthenticated, IsPoster]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, listing_id):
        try:
            listing = Listing.objects.get(pk=listing_id, poster=request.user)
        except Listing.DoesNotExist:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if listing.status not in (ListingStatus.DRAFT, ListingStatus.REJECTED):
            return Response(
                {"detail": "Photos can only be added to draft or rejected listings."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = ListingPhotoUploadSerializer(
            data=request.data,
            context={"listing": listing, "request": request},
        )
        serializer.is_valid(raise_exception=True)
        photo = serializer.save()
        return Response(
            ListingPhotoSerializer(photo, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class PosterListingSubmitView(APIView):
    permission_classes = [IsAuthenticated, IsVerifiedPoster]

    def post(self, request, listing_id):
        try:
            listing = Listing.objects.get(pk=listing_id, poster=request.user)
        except Listing.DoesNotExist:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            listing = submit_listing(listing)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing = (
            Listing.objects.select_related("property_type", "university")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        return Response(serialize_listing(listing, request))


class PosterListingCancelEditView(APIView):
    permission_classes = [IsAuthenticated, IsPoster]

    def post(self, request, listing_id):
        try:
            listing = (
                Listing.objects.select_related("property_type", "university")
                .prefetch_related("photos")
                .get(pk=listing_id, poster=request.user)
            )
        except Listing.DoesNotExist:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            listing = cancel_listing_edit(listing)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing = (
            Listing.objects.select_related("property_type", "university")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        return Response(serialize_listing(listing, request))


class AdminPendingListingListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = (
            Listing.objects.filter(status=ListingStatus.PENDING_REVIEW)
            .select_related("property_type", "university", "poster")
            .prefetch_related("photos")
        )
        return Response(
            ListingSerializer(qs, many=True, context={"request": request}).data
        )


class AdminListingDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, listing_id):
        try:
            listing = (
                Listing.objects.select_related(
                    "property_type", "university", "poster"
                )
                .prefetch_related("photos")
                .get(pk=listing_id)
            )
        except Listing.DoesNotExist:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(serialize_listing(listing, request))


class AdminListingApproveView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, listing_id):
        try:
            listing = Listing.objects.get(pk=listing_id)
        except Listing.DoesNotExist:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            listing = approve_listing(listing, reviewer=request.user)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing = (
            Listing.objects.select_related("property_type", "university", "poster")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        return Response(serialize_listing(listing, request))


class AdminListingRejectView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, listing_id):
        try:
            listing = Listing.objects.get(pk=listing_id)
        except Listing.DoesNotExist:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ListingRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            listing = reject_listing(
                listing,
                reviewer=request.user,
                reason=serializer.validated_data["reason"],
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        listing = (
            Listing.objects.select_related("property_type", "university", "poster")
            .prefetch_related("photos")
            .get(pk=listing.pk)
        )
        return Response(serialize_listing(listing, request))


class AdminReportListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = Report.objects.select_related("listing", "reporter", "resolved_by")
        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter not in ReportStatus.values:
                return Response(
                    {"detail": "Invalid status filter."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(status=status_filter)
        return Response(ReportSerializer(qs, many=True).data)


class AdminReportResolveView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, report_id):
        try:
            report = Report.objects.select_related(
                "listing", "reporter", "resolved_by"
            ).get(pk=report_id)
        except Report.DoesNotExist:
            return Response(
                {"detail": "Report not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ReportResolveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            report = resolve_report(
                report,
                reviewer=request.user,
                status=serializer.validated_data["status"],
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        report = Report.objects.select_related(
            "listing", "reporter", "resolved_by"
        ).get(pk=report.pk)
        return Response(ReportSerializer(report).data)
