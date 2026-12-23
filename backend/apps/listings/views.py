from django.db.models import Count, Q
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.core.media import ensure_disk_headroom, safe_image_response
from apps.core.throttles import ListingCreateThrottle, ListingPhotoThrottle
from apps.listings.models import (
    PUBLIC_PROPERTY_TYPE_STATUSES,
    DisclosureAccessDecision,
    Listing,
    ListingDisclosureGrant,
    ListingPhoto,
    ListingStatus,
    PropertyType,
    PropertyTypeStatus,
    Report,
    ReportStatus,
    normalize_property_type_name,
)
from apps.listings.permissions import IsPoster, IsVerifiedPoster
from apps.listings.serializers import (
    AdminListingSerializer,
    DisclosureGrantCreateSerializer,
    DisclosureGrantRevokeSerializer,
    DisclosureGrantSerializer,
    DisclosureSubjectSerializer,
    ListingApproveSerializer,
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
    MODERATION_HOLD_MESSAGE,
    ModerationHeldError,
    active_disclosure_grant,
    approve_listing,
    cancel_listing_edit,
    create_disclosure_grant,
    filter_public_listings,
    moderate_property_type,
    paginate_queryset,
    record_contact_access,
    reject_listing,
    resolve_report,
    revoke_disclosure_grant,
    submit_listing,
    validate_public_listing_filters,
)
from apps.listings.throttles import (
    ContactAccountThrottle,
    ContactIPThrottle,
    CustomPropertyTypeThrottle,
    ReportAccountThrottle,
    ReportIPThrottle,
)


def serialize_listing(listing: Listing, request) -> dict:
    return ListingSerializer(listing, context={"request": request}).data


def serialize_public_listing(listing: Listing, request) -> dict:
    return PublicListingSerializer(listing, context={"request": request}).data


def _get_published_listing(listing_id: str) -> Listing | None:
    try:
        return (
            Listing.objects.filter(
                status=ListingStatus.PUBLISHED, poster__is_verified_poster=True
            )
            .select_related("property_type", "university", "poster")
            .prefetch_related("photos")
            .get(pk=listing_id)
        )
    except Listing.DoesNotExist:
        return None


class PropertyTypeListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        qs = PropertyType.objects.filter(
            status__in=PUBLIC_PROPERTY_TYPE_STATUSES
        ).order_by("name")[: PropertyType.PUBLIC_LIST_CAP]
        return Response(PropertyTypeSerializer(qs, many=True).data)


class PosterPropertyTypeListView(APIView):
    """System and approved types plus the caller's own pending names only."""

    permission_classes = [IsAuthenticated, IsPoster]

    def get(self, request):
        qs = PropertyType.objects.filter(
            Q(status__in=PUBLIC_PROPERTY_TYPE_STATUSES)
            | Q(status=PropertyTypeStatus.PENDING, created_by=request.user)
        ).order_by("name")[: PropertyType.PUBLIC_LIST_CAP + PropertyType.MAX_PENDING_PER_ACCOUNT]
        return Response(PropertyTypeSerializer(qs, many=True).data)


class AdminPendingPropertyTypeListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = PropertyType.objects.filter(
            status=PropertyTypeStatus.PENDING
        ).order_by("created_at")[:200]
        return Response(PropertyTypeSerializer(qs, many=True).data)


class _AdminPropertyTypeModerateView(APIView):
    permission_classes = [IsAdminUser]
    approve = True

    def post(self, request, type_id):
        try:
            property_type = PropertyType.objects.get(pk=type_id)
        except PropertyType.DoesNotExist:
            return Response(
                {"detail": "Property type not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            property_type = moderate_property_type(
                property_type, approve=self.approve
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PropertyTypeSerializer(property_type).data)


class AdminPropertyTypeApproveView(_AdminPropertyTypeModerateView):
    approve = True


class AdminPropertyTypeRejectView(_AdminPropertyTypeModerateView):
    approve = False


class AdminPropertyTypeCreateView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        name = request.data.get("name")
        if not isinstance(name, str):
            return Response(
                {"detail": "Name is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        name = name.strip()
        if not name or len(name) > 100:
            return Response(
                {"detail": "Name is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        key = normalize_property_type_name(name)
        if PropertyType.objects.filter(normalized_name=key).exists():
            return Response(
                {"detail": "A property type with this name already exists."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        # Staff-created types are approved immediately; poster names are not.
        property_type = PropertyType.objects.create(
            name=name,
            is_system=False,
            status=PropertyTypeStatus.APPROVED,
            created_by=request.user,
        )
        return Response(
            PropertyTypeSerializer(property_type).data,
            status=status.HTTP_201_CREATED,
        )


class PublicListingListView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            validate_public_listing_filters(request.query_params)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        qs = (
            Listing.objects.filter(
                status=ListingStatus.PUBLISHED, poster__is_verified_poster=True
            )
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


class PublicListingPhotoView(APIView):
    """Release only a derivative belonging to a currently public listing."""

    permission_classes = [AllowAny]

    def get(self, request, listing_id, photo_id):
        try:
            photo = ListingPhoto.objects.select_related("listing").get(
                id=photo_id,
                listing_id=listing_id,
                listing__status=ListingStatus.PUBLISHED,
            )
        except ListingPhoto.DoesNotExist:
            return Response(
                {"detail": "Listing photo not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if not photo.published_image:
            return Response(
                {"detail": "Listing photo not found."}, status=status.HTTP_404_NOT_FOUND
            )
        return safe_image_response(photo.published_image)


class PublicListingContactView(APIView):
    """Restricted contact for an active disclosure grant or staff party."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ContactAccountThrottle, ContactIPThrottle]

    def get(self, request, listing_id):
        listing = _get_published_listing(listing_id)
        if listing is None:
            return Response(
                {"detail": "Listing not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        grant = active_disclosure_grant(request.user, listing)
        if not (
            request.user.is_staff
            or listing.poster_id == request.user.id
            or grant is not None
        ):
            record_contact_access(
                listing=listing,
                actor=request.user,
                decision=DisclosureAccessDecision.DENIED,
            )
            return Response(
                {"detail": "You do not have disclosure access for this listing."},
                status=status.HTTP_403_FORBIDDEN,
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
        if grant is not None:
            payload["access_expires_at"] = grant.expires_at
        record_contact_access(
            listing=listing,
            actor=request.user,
            decision=DisclosureAccessDecision.SERVED,
            grant=grant,
        )
        return Response(ListingContactSerializer(payload).data)


class PublicListingReportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ReportIPThrottle, ReportAccountThrottle]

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
    throttle_classes = [ListingCreateThrottle, CustomPropertyTypeThrottle]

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
    throttle_classes = [CustomPropertyTypeThrottle]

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
    throttle_classes = [ListingPhotoThrottle]

    def post(self, request, listing_id):
        # PR-9.42 (ADR-011): photos unlock only after poster verification.
        if not getattr(request.user, "is_verified_poster", False):
            return Response(
                {"detail": "Verify your account to add photos."},
                status=status.HTTP_403_FORBIDDEN,
            )
        ensure_disk_headroom()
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


class PosterListingPhotoPreviewView(APIView):
    """Authorised poster/staff preview; never expose storage paths or originals."""

    permission_classes = [IsAuthenticated]

    def get(self, request, listing_id, photo_id):
        try:
            photo = ListingPhoto.objects.select_related("listing").get(
                id=photo_id, listing_id=listing_id
            )
        except ListingPhoto.DoesNotExist:
            return Response(
                {"detail": "Listing photo not found."}, status=status.HTTP_404_NOT_FOUND
            )
        if not (request.user.is_staff or photo.listing.poster_id == request.user.id):
            return Response(
                {"detail": "Listing photo not found."}, status=status.HTTP_404_NOT_FOUND
            )
        preview = photo.normalized_image or photo.quarantine_image or photo.image
        if not preview:
            return Response(
                {"detail": "Listing photo not found."}, status=status.HTTP_404_NOT_FOUND
            )
        return safe_image_response(preview)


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
        except ModerationHeldError:
            return Response(
                {"detail": MODERATION_HOLD_MESSAGE},
                status=status.HTTP_409_CONFLICT,
            )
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
            .annotate(
                open_report_count=Count(
                    "reports",
                    filter=Q(reports__status=ReportStatus.OPEN),
                )
            )
        )
        return Response(
            AdminListingSerializer(qs, many=True, context={"request": request}).data
        )


class AdminPublishedListingListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        query = (request.query_params.get("query") or "").strip()
        qs = Listing.objects.filter(status=ListingStatus.PUBLISHED).select_related(
            "property_type", "university", "poster"
        ).prefetch_related("photos")
        if query:
            qs = qs.filter(title__icontains=query)
        return Response(
            ListingSerializer(qs[:20], many=True, context={"request": request}).data
        )


class AdminDisclosureSubjectSearchView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        query = (request.query_params.get("query") or "").strip()
        role = (request.query_params.get("role") or "").strip()
        if len(query) < 3:
            return Response({"detail": "Enter at least 3 characters to search."}, status=status.HTTP_400_BAD_REQUEST)
        allowed_roles = (Role.SEEKER, Role.STUDENT, Role.SCOUT)
        if role and role not in (*allowed_roles, "recipient"):
            return Response({"detail": "Unsupported disclosure subject role."}, status=status.HTTP_400_BAD_REQUEST)
        qs = User.objects.filter(is_active=True, email__icontains=query)
        if role == "recipient":
            qs = qs.filter(role__in=(Role.SEEKER, Role.STUDENT))
        elif role:
            qs = qs.filter(role=role)
        else:
            qs = qs.filter(role__in=allowed_roles)
        return Response(DisclosureSubjectSerializer(qs[:10], many=True).data)


class AdminListingDisclosureGrantView(APIView):
    permission_classes = [IsAdminUser]

    def _listing(self, listing_id):
        try:
            return Listing.objects.get(pk=listing_id)
        except Listing.DoesNotExist:
            return None

    def get(self, request, listing_id):
        listing = self._listing(listing_id)
        if listing is None:
            return Response({"detail": "Listing not found."}, status=status.HTTP_404_NOT_FOUND)
        grants = ListingDisclosureGrant.objects.filter(listing=listing).select_related(
            "seeker", "assigned_scout", "issued_by", "revoked_by"
        )
        return Response(DisclosureGrantSerializer(grants, many=True).data)

    def post(self, request, listing_id):
        listing = self._listing(listing_id)
        if listing is None:
            return Response({"detail": "Listing not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DisclosureGrantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            grants = create_disclosure_grant(
                listing=listing,
                issuer=request.user,
                **serializer.validated_data,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        # PR-9.75: one seeker row and one scout row, seeker first.
        return Response(
            DisclosureGrantSerializer(grants, many=True).data,
            status=status.HTTP_201_CREATED,
        )


class AdminDisclosureGrantRevokeView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, listing_id, grant_id):
        try:
            grant = ListingDisclosureGrant.objects.get(pk=grant_id, listing_id=listing_id)
        except ListingDisclosureGrant.DoesNotExist:
            return Response({"detail": "Disclosure grant not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = DisclosureGrantRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            grant = revoke_disclosure_grant(
                grant,
                reviewer=request.user,
                reason=serializer.validated_data["reason"],
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DisclosureGrantSerializer(grant).data)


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
        serializer = ListingApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            listing = approve_listing(
                listing,
                reviewer=request.user,
                checklist=serializer.validated_data["checklist"],
                override_reason=serializer.validated_data.get("override_reason", ""),
                student_eligible_override=serializer.validated_data.get(
                    "student_eligible_override"
                ),
                student_eligibility_reason=serializer.validated_data.get(
                    "student_eligibility_reason", ""
                ),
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
        qs = Report.objects.select_related("listing", "reporter", "resolved_by").order_by(
            "-created_at"
        )
        status_filter = request.query_params.get("status")
        if status_filter:
            if status_filter not in ReportStatus.values:
                return Response(
                    {"detail": "Invalid status filter."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            qs = qs.filter(status=status_filter)
        try:
            page = int(request.query_params.get("page") or 1)
            page_size = int(request.query_params.get("page_size") or 20)
        except (TypeError, ValueError):
            return Response(
                {"detail": "page and page_size must be integers."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if page < 1 or page_size < 1 or page_size > 50:
            return Response(
                {"detail": "page_size must be between 1 and 50."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        total = qs.count()
        rows = list(qs[(page - 1) * page_size : page * page_size])
        poster_ids = {row.listing.poster_id for row in rows}
        from apps.listings.models import ReportEnforcementEvent

        grouped: dict = {}
        if poster_ids:
            events = (
                ReportEnforcementEvent.objects.filter(
                    report__listing__poster_id__in=poster_ids,
                    action__in=(ReportStatus.WARNED, ReportStatus.TAKEN_DOWN),
                )
                .order_by("-created_at")
                .values(
                    "report__listing__poster_id",
                    "report_id",
                    "action",
                    "created_at",
                )
            )
            for event in events:
                bucket = grouped.setdefault(event["report__listing__poster_id"], [])
                if len(bucket) < 20:
                    bucket.append(event)
        return Response(
            {
                "count": total,
                "page": page,
                "page_size": page_size,
                "results": ReportSerializer(
                    rows,
                    many=True,
                    context={"moderator": True, "prior_by_poster": grouped, "request": request},
                ).data,
            }
        )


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
                reason=serializer.validated_data["reason"],
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        report = Report.objects.select_related(
            "listing", "reporter", "resolved_by"
        ).get(pk=report.pk)
        return Response(ReportSerializer(report, context={"moderator": True}).data)
