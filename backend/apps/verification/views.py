from rest_framework import status
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.media import ensure_disk_headroom
from apps.verification.models import VerificationApplication, VerificationStatus
from apps.verification.permissions import IsPoster
from apps.verification.serializers import (
    VerificationApplySerializer,
    VerificationStatusSerializer,
)


def build_status_payload(user) -> dict:
    latest = (
        VerificationApplication.objects.filter(user=user)
        .order_by("-created_at")
        .first()
    )
    has_pending = VerificationApplication.objects.filter(
        user=user, status=VerificationStatus.PENDING
    ).exists()
    can_reapply = not has_pending and (
        latest is None
        or latest.status in (VerificationStatus.REJECTED, VerificationStatus.REVOKED)
        or (
            latest.status == VerificationStatus.APPROVED
            and user.is_verified_poster
            and not user.is_student_verified
        )
    )
    return {
        "application_id": latest.id if latest else None,
        "status": latest.status if latest else None,
        "notes": (latest.notes if latest else None) or "",
        "has_approval_letter": bool(latest and latest.approval_letter),
        "reviewed_at": latest.reviewed_at if latest else None,
        "created_at": latest.created_at if latest else None,
        "is_verified_poster": user.is_verified_poster,
        "is_student_verified": user.is_student_verified,
        "can_reapply": can_reapply,
    }


class VerificationApplyView(APIView):
    permission_classes = [IsAuthenticated, IsPoster]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        ensure_disk_headroom()
        serializer = VerificationApplySerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        application = serializer.save()
        return Response(
            {
                "id": str(application.id),
                "status": application.status,
                "has_approval_letter": application.has_approval_letter,
            },
            status=status.HTTP_201_CREATED,
        )


class VerificationStatusView(APIView):
    permission_classes = [IsAuthenticated, IsPoster]

    def get(self, request):
        payload = build_status_payload(request.user)
        return Response(VerificationStatusSerializer(payload).data)
