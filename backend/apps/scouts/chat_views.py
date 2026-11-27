from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.media import (
    ensure_disk_headroom,
    open_private_file,
    private_file_response,
)
from apps.core.throttles import ChatPollThrottle, ChatWriteThrottle
from apps.scouts.chat_serializers import (
    ChatAttachmentCreateSerializer,
    ChatMessageSerializer,
    ChatTextCreateSerializer,
)
from apps.scouts.chat_services import (
    clamp_poll_limit,
    get_accessible_brief,
    get_or_create_thread,
    list_messages,
    post_attachment_message,
    post_location_message,
    post_text_message,
)
from apps.scouts.models import ChatMessage, ChatMessageKind


def _bounded_validation_response(exc: ValidationError) -> Response:
    """Return a fixed-shape 400; do not echo cursor material or stack detail."""
    messages = getattr(exc, "messages", None)
    detail = messages[0] if messages else "Invalid chat request."
    return Response({"detail": str(detail)}, status=status.HTTP_400_BAD_REQUEST)


class BriefChatView(APIView):
    """GET poll / POST message for a scout-brief thread (ADR-009)."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    throttle_classes = [ChatPollThrottle, ChatWriteThrottle]

    def get(self, request, brief_id):
        brief = get_accessible_brief(request.user, brief_id)
        if brief is None:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            thread = get_or_create_thread(brief)
        except ValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            limit = clamp_poll_limit(request.query_params.get("limit"))
            messages = list_messages(
                thread,
                brief=brief,
                caller=request.user,
                after_id=request.query_params.get("after"),
                limit=limit,
            )
        except ValidationError as exc:
            return _bounded_validation_response(exc)
        return Response(ChatMessageSerializer(messages, many=True).data)

    def post(self, request, brief_id):
        brief = get_accessible_brief(request.user, brief_id)
        if brief is None:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            thread = get_or_create_thread(brief)
        except ValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_404_NOT_FOUND,
            )

        if request.content_type and "multipart" in request.content_type:
            ensure_disk_headroom()
            serializer = ChatAttachmentCreateSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            data = serializer.validated_data
            try:
                message = post_attachment_message(
                    thread=thread,
                    sender=request.user,
                    upload=data["file"],
                    kind=data["kind"],
                    body=data.get("body") or "",
                    quote_source_type=data.get("quote_source_type") or "",
                    quote_source_id=data.get("quote_source_id"),
                )
            except ValidationError as exc:
                return Response(
                    {"detail": str(exc)},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            return Response(
                ChatMessageSerializer(message).data,
                status=status.HTTP_201_CREATED,
            )

        serializer = ChatTextCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        kind = data.get("kind") or ChatMessageKind.TEXT
        try:
            if kind == ChatMessageKind.LOCATION:
                message = post_location_message(
                    thread=thread,
                    sender=request.user,
                    lat=data.get("lat"),
                    lng=data.get("lng"),
                    label=data.get("location_label") or data.get("body") or "",
                    quote_source_type=data.get("quote_source_type") or "",
                    quote_source_id=data.get("quote_source_id"),
                )
            else:
                message = post_text_message(
                    thread=thread,
                    sender=request.user,
                    body=data.get("body") or "",
                    quote_source_type=data.get("quote_source_type") or "",
                    quote_source_id=data.get("quote_source_id"),
                )
        except ValidationError as exc:
            return Response(
                {"detail": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            ChatMessageSerializer(message).data,
            status=status.HTTP_201_CREATED,
        )


class BriefChatFileView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, brief_id, message_id):
        brief = get_accessible_brief(request.user, brief_id)
        if brief is None:
            return Response(
                {"detail": "Brief not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            message = ChatMessage.objects.select_related("thread").get(
                pk=message_id, thread__brief_id=brief.id
            )
        except ChatMessage.DoesNotExist:
            return Response(
                {"detail": "File not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not message.attachment:
            return Response(
                {"detail": "File not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        try:
            opened = open_private_file(message.attachment)
        except Exception:
            return Response(
                {"detail": "File not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return private_file_response(
            opened,
            filename=getattr(message.attachment, "name", "") or "download",
        )
