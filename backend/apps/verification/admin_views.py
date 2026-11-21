from rest_framework import status
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.media import open_private_file, private_file_response
from apps.verification.admin_serializers import (
    AdminVerificationApproveSerializer,
    AdminVerificationDetailSerializer,
    AdminVerificationListSerializer,
    AdminVerificationRejectSerializer,
    AdminVerificationRevokeSerializer,
)
from apps.verification.models import (
    VaultAccessDecision,
    VerificationApplication,
    VerificationStatus,
)
from apps.verification.services import (
    approve_application,
    record_vault_access,
    reject_application,
    revoke_application,
)

VAULT_FIELDS = frozenset({"id_front", "id_back", "selfie", "approval_letter"})


def _get_application(application_id) -> VerificationApplication | None:
    try:
        return VerificationApplication.objects.select_related(
            "user", "reviewed_by"
        ).get(pk=application_id)
    except VerificationApplication.DoesNotExist:
        return None


class AdminPendingVerificationListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        qs = (
            VerificationApplication.objects.filter(status=VerificationStatus.PENDING)
            .select_related("user")
            .order_by("created_at")
        )
        return Response(
            AdminVerificationListSerializer(qs, many=True).data
        )


class AdminVerificationDetailView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, application_id):
        application = _get_application(application_id)
        if application is None:
            return Response(
                {"detail": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response(AdminVerificationDetailSerializer(application).data)


class AdminVerificationFileView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request, application_id, field):
        if field not in VAULT_FIELDS:
            record_vault_access(application=None, actor=request.user, field=field, decision=VaultAccessDecision.DENIED, request_id=request.headers.get("X-Request-ID"))
            return Response(
                {"detail": "Unknown document field."},
                status=status.HTTP_404_NOT_FOUND,
            )
        application = _get_application(application_id)
        if application is None:
            record_vault_access(application=None, actor=request.user, field=field, decision=VaultAccessDecision.DENIED, request_id=request.headers.get("X-Request-ID"))
            return Response(
                {"detail": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        file_field = getattr(application, field, None)
        if not file_field:
            record_vault_access(
                application=application,
                actor=request.user,
                field=field,
                decision=VaultAccessDecision.DENIED,
                request_id=request.headers.get("X-Request-ID"),
            )
            return Response(
                {"detail": "File not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        request_id = request.headers.get("X-Request-ID")
        try:
            opened = open_private_file(file_field)
        except Exception:
            # Storage-open failures must never be recorded as SERVED (NF-SEC-015).
            record_vault_access(
                application=application,
                actor=request.user,
                field=field,
                decision=VaultAccessDecision.FAILED,
                request_id=request_id,
            )
            return Response(
                {"detail": "File could not be opened."},
                status=status.HTTP_404_NOT_FOUND,
            )
        record_vault_access(
            application=application,
            actor=request.user,
            field=field,
            decision=VaultAccessDecision.SERVED,
            request_id=request_id,
        )
        return private_file_response(
            opened,
            filename=getattr(file_field, "name", "") or "download",
        )


class AdminVerificationApproveView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, application_id):
        application = _get_application(application_id)
        if application is None:
            return Response(
                {"detail": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if application.status != VerificationStatus.PENDING:
            return Response(
                {"detail": "Only pending applications can be approved."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = AdminVerificationApproveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        approve_application(
            application,
            reviewer=request.user,
            attestation=serializer.validated_data["attestation"],
        )
        application = _get_application(application_id)
        return Response(AdminVerificationDetailSerializer(application).data)


class AdminVerificationRejectView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, application_id):
        application = _get_application(application_id)
        if application is None:
            return Response(
                {"detail": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if application.status != VerificationStatus.PENDING:
            return Response(
                {"detail": "Only pending applications can be rejected."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = AdminVerificationRejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reject_application(
            application,
            reviewer=request.user,
            notes=serializer.validated_data["notes"],
        )
        application = _get_application(application_id)
        return Response(AdminVerificationDetailSerializer(application).data)


class AdminVerificationRevokeView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, application_id):
        application = _get_application(application_id)
        if application is None:
            return Response(
                {"detail": "Application not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if application.status != VerificationStatus.APPROVED:
            return Response(
                {"detail": "Only approved applications can be revoked."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = AdminVerificationRevokeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        application = revoke_application(
            application,
            reviewer=request.user,
            reason=serializer.validated_data["reason"],
        )
        return Response(AdminVerificationDetailSerializer(application).data)
