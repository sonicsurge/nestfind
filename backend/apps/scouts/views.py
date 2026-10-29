from django.db import transaction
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
    AdminScoutBriefSerializer,
    AssignScoutSerializer,
    BriefShareLinkSerializer,
    PublicBriefShareSerializer,
    ScoutBriefCreateSerializer,
    ScoutBriefSerializer,
    ScoutStageUpdateSerializer,
    ViewingSerializer,
)
from apps.scouts.services import (
    assign_scout,
    confirm_viewing,
    create_or_rotate_share,
    get_active_brief_by_share_token,
    record_viewing,
    revoke_share,
    set_lease_confirmed,
    set_service_fee_paid,
    set_service_fee_quote,
    share_public_url,
    update_brief_stage,
    update_commission,
)


def _brief_response(
    brief: ScoutBrief, request=None, serializer_class=ScoutBriefSerializer
) -> Response:
    brief = (
        ScoutBrief.objects.select_related("client", "assigned_scout")
        .prefetch_related("stage_logs__updated_by")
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
            .prefetch_related("stage_logs__updated_by")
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
            .prefetch_related("stage_logs__updated_by")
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
            if "guardian_note" in serializer.validated_data:
                update_kwargs["guardian_note"] = serializer.validated_data[
                    "guardian_note"
                ]
            brief = update_brief_stage(brief, **update_kwargs)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _brief_response(brief, request)


class ScoutViewingCreateView(APIView):
    permission_classes = [IsAuthenticated, IsScout]

    def post(self, request, brief_id):
        try:
            brief = ScoutBrief.objects.get(pk=brief_id, assigned_scout=request.user)
        except ScoutBrief.DoesNotExist:
            return Response(
                {"detail": "Brief not found."}, status=status.HTTP_404_NOT_FOUND
            )
        serializer = ViewingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            viewing = record_viewing(
                brief=brief,
                actor=request.user,
                completed=serializer.validated_data["completed"],
                evidence_note=serializer.validated_data.get("evidence_note", ""),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"id": str(viewing.id), "status": viewing.status},
            status=status.HTTP_201_CREATED,
        )


class SeekerViewingConfirmView(APIView):
    permission_classes = [IsAuthenticated, IsSeekerOrStudent]

    def post(self, request, brief_id, viewing_id):
        from apps.scouts.models import ViewingRecord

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
        return Response({"id": str(viewing.id), "confirmed": True})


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
            AdminScoutBriefSerializer(qs, many=True, context={"request": request}).data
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
            with transaction.atomic():
                if "service_fee_paid" in data:
                    set_service_fee_paid(
                        brief,
                        paid=data["service_fee_paid"],
                        actor=request.user,
                        reason=data.get("reason", ""),
                        override=data.get("viewing_override", False),
                    )
                if "lease_confirmed" in data:
                    set_lease_confirmed(
                        brief,
                        confirmed=data["lease_confirmed"],
                        actor=request.user,
                        reason=data.get("reason", ""),
                    )
                if "service_fee_quoted_ksh" in data:
                    set_service_fee_quote(
                        brief,
                        amount=data["service_fee_quoted_ksh"],
                        actor=request.user,
                        reason=data.get("reason", ""),
                    )
                if "commission_amount_ksh" in data or "commission_paid" in data:
                    kwargs = {"actor": request.user, "reason": data["reason"]}
                    if "commission_amount_ksh" in data:
                        kwargs["amount"] = data["commission_amount_ksh"]
                    if "commission_paid" in data:
                        kwargs["paid"] = data["commission_paid"]
                    update_commission(brief, **kwargs)
        except ValueError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return _brief_response(brief, request, AdminScoutBriefSerializer)


class AdminScoutListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        scouts = User.objects.filter(role=Role.SCOUT, is_active=True).order_by("email")
        return Response([{"id": str(s.id), "email": s.email} for s in scouts])
