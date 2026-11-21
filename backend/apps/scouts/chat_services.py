"""Scout-brief chat helpers (ADR-009)."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.core.media import (
    CHAT_DOCUMENT_TYPES,
    IMAGE_TYPES,
    MediaValidationError,
    validate_upload,
)
from apps.core.quotas import assert_chat_quotas
from apps.scouts.models import (
    ChatMessage,
    ChatMessageKind,
    ChatQuoteSourceType,
    ChatThread,
    ScoutBrief,
    ScoutStageLog,
)

CHAT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def user_can_access_brief_chat(user, brief: ScoutBrief) -> bool:
    if user is None or not getattr(user, "is_authenticated", False):
        return False
    if brief.assigned_scout_id is None:
        return False
    return user.id in (brief.client_id, brief.assigned_scout_id)


def get_accessible_brief(user, brief_id) -> ScoutBrief | None:
    try:
        brief = ScoutBrief.objects.select_related("client", "assigned_scout").get(
            pk=brief_id
        )
    except ScoutBrief.DoesNotExist:
        return None
    if not user_can_access_brief_chat(user, brief):
        return None
    return brief


@transaction.atomic
def get_or_create_thread(brief: ScoutBrief) -> ChatThread:
    if brief.assigned_scout_id is None:
        raise ValidationError("Chat is unavailable until a scout is assigned.")
    thread, _ = ChatThread.objects.get_or_create(brief=brief)
    return thread


def list_messages(thread: ChatThread, *, after_id=None, limit: int = 100):
    qs = thread.messages.select_related(
        "sender",
        "reply_to",
        "reply_to__sender",
        "quoted_stage_log",
        "quoted_stage_log__updated_by",
    )
    if after_id:
        try:
            anchor = thread.messages.get(pk=after_id)
        except ChatMessage.DoesNotExist:
            return qs.none()
        qs = qs.filter(created_at__gt=anchor.created_at)
    return qs.order_by("created_at")[:limit]


def _resolve_quote_source(
    thread: ChatThread, *, source_type: str = "", source_id=None
) -> dict:
    """Resolve a quote without revealing whether an inaccessible ID exists."""
    if not source_type and not source_id:
        return {
            "quote_source_type": "",
            "reply_to": None,
            "quoted_stage_log": None,
        }
    if not source_type or not source_id:
        raise ValidationError("quote_source_type and quote_source_id are required together.")

    if source_type == ChatQuoteSourceType.CHAT_MESSAGE:
        try:
            reply_to = thread.messages.get(pk=source_id)
        except ChatMessage.DoesNotExist as exc:
            raise ValidationError("quote source is not accessible in this brief.") from exc
        return {
            "quote_source_type": ChatQuoteSourceType.CHAT_MESSAGE,
            "reply_to": reply_to,
            "quoted_stage_log": None,
        }

    if source_type == ChatQuoteSourceType.STAGE_LOG:
        try:
            stage_log = ScoutStageLog.objects.get(pk=source_id, brief_id=thread.brief_id)
        except ScoutStageLog.DoesNotExist as exc:
            raise ValidationError("quote source is not accessible in this brief.") from exc
        return {
            "quote_source_type": ChatQuoteSourceType.STAGE_LOG,
            "reply_to": None,
            "quoted_stage_log": stage_log,
        }

    raise ValidationError("Unsupported quote source type.")


def post_text_message(
    *,
    thread: ChatThread,
    sender,
    body: str,
    quote_source_type: str = "",
    quote_source_id=None,
) -> ChatMessage:
    text = (body or "").strip()
    if not text:
        raise ValidationError("Message body is required.")
    quote_source = _resolve_quote_source(
        thread, source_type=quote_source_type, source_id=quote_source_id
    )
    return ChatMessage.objects.create(
        thread=thread,
        sender=sender,
        kind=ChatMessageKind.TEXT,
        body=text,
        **quote_source,
    )


def post_location_message(
    *,
    thread: ChatThread,
    sender,
    lat,
    lng,
    label: str = "",
    quote_source_type: str = "",
    quote_source_id=None,
) -> ChatMessage:
    if lat is None or lng is None:
        raise ValidationError("lat and lng are required for location messages.")
    quote_source = _resolve_quote_source(
        thread, source_type=quote_source_type, source_id=quote_source_id
    )
    return ChatMessage.objects.create(
        thread=thread,
        sender=sender,
        kind=ChatMessageKind.LOCATION,
        body=(label or "").strip(),
        location_label=(label or "").strip(),
        lat=lat,
        lng=lng,
        **quote_source,
    )


def post_attachment_message(
    *,
    thread: ChatThread,
    sender,
    upload,
    kind: str,
    body: str = "",
    quote_source_type: str = "",
    quote_source_id=None,
) -> ChatMessage:
    if kind not in (ChatMessageKind.IMAGE, ChatMessageKind.FILE):
        raise ValidationError("Attachment kind must be image or file.")
    if upload is None:
        raise ValidationError("File is required.")
    if (getattr(upload, "size", 0) or 0) > CHAT_MAX_UPLOAD_BYTES:
        raise ValidationError("File must be 5 MB or smaller.")
    try:
        validate_upload(
            upload,
            allowed_types=IMAGE_TYPES if kind == ChatMessageKind.IMAGE else CHAT_DOCUMENT_TYPES,
        )
        assert_chat_quotas(
            sender=sender,
            brief=thread.brief,
            additional_bytes=int(getattr(upload, "size", 0) or 0),
        )
    except MediaValidationError as exc:
        raise ValidationError(str(exc)) from exc
    quote_source = _resolve_quote_source(
        thread, source_type=quote_source_type, source_id=quote_source_id
    )
    # Do not persist the client-supplied original filename in message body.
    default_body = "image" if kind == ChatMessageKind.IMAGE else "attachment"
    return ChatMessage.objects.create(
        thread=thread,
        sender=sender,
        kind=kind,
        body=(body or "").strip() or default_body,
        attachment=upload,
        **quote_source,
    )
