from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.core.throttles import BriefCreateThrottle
from apps.listings.throttles import GuardianShareIPThrottle, GuardianSharePrefixThrottle
from apps.scouts.models import ScoutBrief, ScoutStage, ViewingRecord
from apps.scouts.permissions import IsScout, IsSeekerOrStudent
from apps.scouts.serializers import (
    AdminFinanceReasonSerializer,
    AdminScoutBriefSerializer,
    AssignScoutSerializer,
    BriefShareLinkSerializer,
    CommissionAmountSerializer,
    PublicBriefShareSerializer,
    ScoutBriefCreateSerializer,
    ScoutBriefSerializer,
    ScoutStageUpdateSerializer,
    ServiceFeeQuoteSerializer,
    ViewingAttendanceSerializer,
    ViewingScheduleSerializer,
    ViewingStaffOverrideSerializer,
)
from apps.scouts.services import (
    assign_scout,
    clear_commission_amount,
    confirm_lease,
    confirm_viewing,
    create_or_rotate_share,
    get_active_brief_by_share_token,
    mark_commission_paid,
    mark_service_fee_paid,
    quote_service_fee,
    record_viewing_attendance,
    reverse_commission_paid,
    reverse_lease,
    reverse_service_fee_paid,
    revoke_share,
    schedule_viewing,
    set_commission_amount,
    share_public_url,
    staff_override_complete_viewing,
    update_brief_stage,
)


def _brief_response(
    brief: ScoutBrief, request=None, serializer_class=ScoutBriefSerializer
) -> Response:
    brief = (
        ScoutBrief.objects.select_related("client", "assigned_scout")
        .prefetch_related("stage_logs__updated_by", "viewings")
        .get(pk=brief.pk)
    )
    return Response(serializer_class(brief, context={"request": request}).data)


class SeekerBriefListCreateView(APIView):
    permission_classes = [IsAuthenticated, IsSeekerOrStudent]
    throttle_classes = [BriefCreateThrottle]

    def get(self, request):
        qs = (
            ScoutBrief.objects.filter(client=request.user)
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by", "viewings")
        )
        return Response(
            ScoutBriefSerializer(qs, many=True, context={"request": request}).data
        )

    def post(self, request):
        serializer = ScoutBriefCreateSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        brief = serializer.save()
        brief = (
            ScoutBrief.objects.select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by", "viewings")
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
                .prefetch_related("stage_logs__updated_by", "viewings")
                .get(pk=brief_id, client=request.user)
            )
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(ScoutBriefSerializer(brief, context={"request": request}).data)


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
            "token": brief._issued_share_token,
            "url": share_public_url(brief._issued_share_token),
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
    throttle_classes = [GuardianShareIPThrottle, GuardianSharePrefixThrottle]

    def get(self, request, token):
        brief = get_active_brief_by_share_token(token)
        if brief is None:
            return Response(
                {"detail": "Share link not found or expired."},
                status=status.HTTP_404_NOT_FOUND,
            )
        payload = PublicBriefShareSerializer.from_brief(brief, request=request)
        response = Response(PublicBriefShareSerializer(payload).data)
        response["Cache-Control"] = "no-store"
        response["Referrer-Policy"] = "no-referrer"
        return response


class ScoutBriefListView(APIView):
    permission_classes = [IsAuthenticated, IsScout]

    def get(self, request):
        qs = (
            ScoutBrief.objects.filter(assigned_scout=request.user)
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by", "viewings")
        )
        stage = request.query_params.get("stage")
        if stage:
            qs = qs.filter(current_stage=stage)
        return Response(
            ScoutBriefSerializer(qs, many=True, context={"request": request}).data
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
            update_kwargs = {
                "stage": serializer.validated_data["stage"],
                "notes": serializer.validated_data.get("notes") or "",
                "updated_by": request.user,
            }
            if "guardian_update" in serializer.validated_data:
                update_kwargs["guardian_update"] = serializer.validated_data[
                    "guardian_update"
                ]
            brief = update_brief_stage(brief, **update_kwargs)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _brief_response(brief, request)


class ScoutViewingCreateView(APIView):
    """Schedule only — attendance and completion are separate actions (ADR-016)."""

    permission_classes = [IsAuthenticated, IsScout]

    def post(self, request, brief_id):
        try:
            brief = ScoutBrief.objects.get(pk=brief_id, assigned_scout=request.user)
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."}, status=status.HTTP_404_NOT_FOUND
            )
        serializer = ViewingScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            viewing = schedule_viewing(
                brief=brief,
                actor=request.user,
                listing_id=serializer.validated_data["listing_id"],
                scheduled_for=serializer.validated_data["scheduled_for"],
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {
                "id": str(viewing.id),
                "status": viewing.status,
                "listing_id": str(viewing.listing_id),
                "scheduled_for": viewing.scheduled_for,
            },
            status=status.HTTP_201_CREATED,
        )


class ScoutViewingAttendView(APIView):
    permission_classes = [IsAuthenticated, IsScout]

    def post(self, request, brief_id, viewing_id):
        try:
            viewing = ViewingRecord.objects.select_related("brief").get(
                pk=viewing_id, brief_id=brief_id, brief__assigned_scout=request.user
            )
        except ViewingRecord.DoesNotExist:
            return Response(
                {"detail": "Viewing not found."}, status=status.HTTP_404_NOT_FOUND
            )
        serializer = ViewingAttendanceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            viewing = record_viewing_attendance(
                viewing=viewing,
                actor=request.user,
                evidence_note=serializer.validated_data["evidence_note"],
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": str(viewing.id), "status": viewing.status})


class SeekerViewingConfirmView(APIView):
    permission_classes = [IsAuthenticated, IsSeekerOrStudent]

    def post(self, request, brief_id, viewing_id):
        try:
            viewing = ViewingRecord.objects.select_related("brief").get(
                pk=viewing_id, brief_id=brief_id, brief__client=request.user
            )
            viewing = confirm_viewing(viewing=viewing, client=request.user)
        except ViewingRecord.DoesNotExist:
            return Response(
                {"detail": "Viewing not found."}, status=status.HTTP_404_NOT_FOUND
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"id": str(viewing.id), "status": viewing.status, "confirmed": True}
        )


class AdminViewingOverrideCompleteView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id, viewing_id):
        try:
            viewing = ViewingRecord.objects.select_related("brief").get(
                pk=viewing_id, brief_id=brief_id
            )
        except ViewingRecord.DoesNotExist:
            return Response(
                {"detail": "Viewing not found."}, status=status.HTTP_404_NOT_FOUND
            )
        serializer = ViewingStaffOverrideSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            viewing = staff_override_complete_viewing(
                viewing=viewing,
                actor=request.user,
                reason=serializer.validated_data["reason"],
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"id": str(viewing.id), "status": viewing.status})


class AdminUnassignedBriefListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = (
            ScoutBrief.objects.filter(
                assigned_scout__isnull=True, current_stage=ScoutStage.BRIEF
            )
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by", "viewings")
        )
        return Response(
            AdminScoutBriefSerializer(qs, many=True, context={"request": request}).data
        )


class AdminBriefListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = (
            ScoutBrief.objects.all()
            .select_related("client", "assigned_scout")
            .prefetch_related("stage_logs__updated_by", "viewings")
        )
        return Response(
            AdminScoutBriefSerializer(qs, many=True, context={"request": request}).data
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


def _admin_brief_or_404(brief_id):
    try:
        return ScoutBrief.objects.get(pk=brief_id)
    except ScoutBrief.DoesNotExist:
        return None


def _run_finance_action(request, brief_id, serializer_class, action):
    brief = _admin_brief_or_404(brief_id)
    if brief is None:
        return Response(
            {"detail": "Brief not found."},
            status=status.HTTP_404_NOT_FOUND,
        )
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        brief = action(brief, actor=request.user, **serializer.validated_data)
    except ValueError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
    return _brief_response(brief, request, AdminScoutBriefSerializer)


class AdminQuoteServiceFeeView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            ServiceFeeQuoteSerializer,
            lambda brief, actor, amount, reason: quote_service_fee(
                brief, amount=amount, actor=actor, reason=reason
            ),
        )


class AdminMarkServiceFeePaidView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: mark_service_fee_paid(
                brief, actor=actor, reason=reason
            ),
        )


class AdminReverseServiceFeePaidView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: reverse_service_fee_paid(
                brief, actor=actor, reason=reason
            ),
        )


class AdminConfirmLeaseView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: confirm_lease(
                brief, actor=actor, reason=reason
            ),
        )


class AdminReverseLeaseView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: reverse_lease(
                brief, actor=actor, reason=reason
            ),
        )


class AdminSetCommissionAmountView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            CommissionAmountSerializer,
            lambda brief, actor, amount, reason: set_commission_amount(
                brief, amount=amount, actor=actor, reason=reason
            ),
        )


class AdminClearCommissionAmountView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: clear_commission_amount(
                brief, actor=actor, reason=reason
            ),
        )


class AdminMarkCommissionPaidView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: mark_commission_paid(
                brief, actor=actor, reason=reason
            ),
        )


class AdminReverseCommissionPaidView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, brief_id):
        return _run_finance_action(
            request,
            brief_id,
            AdminFinanceReasonSerializer,
            lambda brief, actor, reason: reverse_commission_paid(
                brief, actor=actor, reason=reason
            ),
        )


class AdminScoutListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        scouts = User.objects.filter(role=Role.SCOUT, is_active=True).order_by("email")
        return Response([{"id": str(s.id), "email": s.email} for s in scouts])
