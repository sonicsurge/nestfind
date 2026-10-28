from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.core.throttles import BriefCreateThrottle
from apps.scouts.models import ScoutBrief, ScoutStage
from apps.scouts.permissions import IsScout, IsSeekerOrStudent
from apps.scouts.serializers import (
    AdminBriefPatchSerializer,
    AssignScoutSerializer,
    BriefShareLinkSerializer,
    PublicBriefShareSerializer,
    ScoutBriefCreateSerializer,
    ScoutBriefSerializer,
    ScoutStageUpdateSerializer,
)
from apps.scouts.services import (
    assign_scout,
    create_or_rotate_share,
    get_active_brief_by_share_token,
    revoke_share,
    set_lease_confirmed,
    set_service_fee_paid,
    share_public_url,
    update_brief_stage,
)


def _brief_response(brief: ScoutBrief, request=None) -> Response:
    brief = (
        ScoutBrief.objects.select_related("client", "assigned_scout")
        .prefetch_related("stage_logs__updated_by")
        .get(pk=brief.pk)
    )
    return Response(
        ScoutBriefSerializer(brief, context={"request": request}).data
    )


class SeekerBriefListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsSeekerOrStudent]
    throttle_classes = [BriefCreateThrottle]

    def get(self, request):
        qs = (
            ScoutBrief.objects.filter(client=request.user)
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by")
        )
        return Response(
            ScoutBriefSerializer(
                qs, many=True, context={"request": request}
            ).data
        )

    def post(self, request):
        serializer = ScoutBriefCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        brief = serializer.save()
        brief = (
            ScoutBrief.objects.select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by")
            .get(pk=brief.pk)
        )
        return Response(
            ScoutBriefSerializer(brief, context={"request": request}).data,
            status=status.HTTP_201_CREATED,
        )


class SeekerBriefDetailView(APIView):
    permission_classes = [IsAuthenticated, IsSeekerOrStudent]

    def get(self, request, brief_id):
        try:
            brief = (
                ScoutBrief.objects.select_related("client", "assigned_scout")
                .prefetch_related("stage_logs__updated_by")
                .get(pk=brief_id, client=request.user)
            )
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(
            ScoutBriefSerializer(brief, context={"request": request}).data
        )


class SeekerBriefShareView(APIView):
    """Create/rotate (POST) or revoke (DELETE) a parent/guardian share link."""

    permission_classes = [IsAuthenticated, IsSeekerOrStudent]

    def _get_owned_brief(self, request, brief_id):
        try:
            return ScoutBrief.objects.get(pk=brief_id, client=request.user)
        except ScoutBrief.DoesNotExist:
            return None

    def post(self, request, brief_id):
        brief = self._get_owned_brief(request, brief_id)
        if brief is None:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        brief = create_or_rotate_share(brief)
        payload = {
            "token": brief.share_token,
            "url": share_public_url(brief.share_token),
            "expires_at": brief.share_expires_at,
        }
        return Response(BriefShareLinkSerializer(payload).data)

    def delete(self, request, brief_id):
        brief = self._get_owned_brief(request, brief_id)
        if brief is None:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        revoke_share(brief)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PublicBriefShareView(APIView):
    """AllowAny read-only brief summary for parent/guardian share tokens."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token):
        brief = get_active_brief_by_share_token(token)
        if brief is None:
            return Response(
                {"detail": "Share link not found or expired."},
                status=status.HTTP_404_NOT_FOUND,
            )
        payload = PublicBriefShareSerializer.from_brief(brief, request=request)
        return Response(PublicBriefShareSerializer(payload).data)


class ScoutBriefListView(APIView):
    permission_classes = [IsAuthenticated, IsScout]

    def get(self, request):
        qs = (
            ScoutBrief.objects.filter(assigned_scout=request.user)
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by")
        )
        stage = request.query_params.get("stage")
        if stage:
            qs = qs.filter(current_stage=stage)
        return Response(
            ScoutBriefSerializer(
                qs, many=True, context={"request": request}
            ).data
        )


class ScoutBriefStageUpdateView(APIView):
    permission_classes = [IsAuthenticated, IsScout]

    def patch(self, request, brief_id):
        try:
            brief = ScoutBrief.objects.get(pk=brief_id, assigned_scout=request.user)
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = ScoutStageUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            brief = update_brief_stage(
                brief,
                stage=serializer.validated_data["stage"],
                notes=serializer.validated_data.get("notes") or "",
                updated_by=request.user,
                service_fee_paid=serializer.validated_data.get("service_fee_paid"),
            )
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _brief_response(brief, request)


class AdminUnassignedBriefListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = (
            ScoutBrief.objects.filter(
                assigned_scout__isnull=True, current_stage=ScoutStage.BRIEF
            )
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by")
        )
        return Response(
            ScoutBriefSerializer(
                qs, many=True, context={"request": request}
            ).data
        )


class AdminBriefListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = (
            ScoutBrief.objects.all()
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by")
        )
        return Response(
            ScoutBriefSerializer(
                qs, many=True, context={"request": request}
            ).data
        )


class AdminAssignScoutView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        try:
            brief = ScoutBrief.objects.get(pk=brief_id)
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = AssignScoutSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        scout = serializer.context["scout"]
        try:
            brief = assign_scout(brief, scout=scout, assigned_by=request.user)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _brief_response(brief, request)


class AdminBriefPatchView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, brief_id):
        try:
            brief = ScoutBrief.objects.get(pk=brief_id)
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = AdminBriefPatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            if "service_fee_paid" in data:
                set_service_fee_paid(brief, paid=data["service_fee_paid"])
            if "lease_confirmed" in data:
                set_lease_confirmed(brief, confirmed=data["lease_confirmed"])
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        update_fields = []
        for field in (
            "service_fee_quoted_ksh",
            "commission_amount_ksh",
            "commission_paid",
        ):
            if field in data:
                setattr(brief, field, data[field])
                update_fields.append(field)
        if update_fields:
            update_fields.append("updated_at")
            brief.save(update_fields=update_fields)
        return _brief_response(brief, request)


class AdminScoutListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        scouts = User.objects.filter(role=Role.SCOUT, is_active=True).order_by(
            "email"
        )
        return Response(
            [{"id": str(s.id), "email": s.email} for s in scouts]
        )
