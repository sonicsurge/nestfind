"""Scout-brief chat helpers (ADR-009)."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.scouts.models import (
    ChatMessage,
    ChatMessageKind,
    ChatThread,
    ScoutBrief,
)

CHAT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_FILE_TYPES = {
    "application/pdf",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain",
}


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
    qs = thread.messages.select_related("sender", "reply_to", "reply_to__sender")
    if after_id:
        try:
            anchor = thread.messages.get(pk=after_id)
        except ChatMessage.DoesNotExist:
            return qs.none()
        qs = qs.filter(created_at__gt=anchor.created_at)
    return qs.order_by("created_at")[:limit]


def _validate_reply(thread: ChatThread, reply_to_id) -> ChatMessage | None:
    if not reply_to_id:
        return None
    try:
        msg = thread.messages.get(pk=reply_to_id)
    except ChatMessage.DoesNotExist as exc:
        raise ValidationError("reply_to must be a message on this thread.") from exc
    return msg


def post_text_message(
    *,
    thread: ChatThread,
    sender,
    body: str,
    reply_to_id=None,
    quote_body: str = "",
    quote_from: str = "",
) -> ChatMessage:
    text = (body or "").strip()
    if not text:
        raise ValidationError("Message body is required.")
    reply = _validate_reply(thread, reply_to_id)
    return ChatMessage.objects.create(
        thread=thread,
        sender=sender,
        kind=ChatMessageKind.TEXT,
        body=text,
        reply_to=reply,
        quote_body=(quote_body or "").strip() if reply is None else "",
        quote_from=(quote_from or "").strip() if reply is None else "",
    )


def post_location_message(
    *,
    thread: ChatThread,
    sender,
    lat,
    lng,
    label: str = "",
    reply_to_id=None,
    quote_body: str = "",
    quote_from: str = "",
) -> ChatMessage:
    if lat is None or lng is None:
        raise ValidationError("lat and lng are required for location messages.")
    reply = _validate_reply(thread, reply_to_id)
    return ChatMessage.objects.create(
        thread=thread,
        sender=sender,
        kind=ChatMessageKind.LOCATION,
        body=(label or "").strip(),
        location_label=(label or "").strip(),
        lat=lat,
        lng=lng,
        reply_to=reply,
        quote_body=(quote_body or "").strip() if reply is None else "",
        quote_from=(quote_from or "").strip() if reply is None else "",
    )


def post_attachment_message(
    *,
    thread: ChatThread,
    sender,
    upload,
    kind: str,
    body: str = "",
    reply_to_id=None,
    quote_body: str = "",
    quote_from: str = "",
) -> ChatMessage:
    if kind not in (ChatMessageKind.IMAGE, ChatMessageKind.FILE):
        raise ValidationError("Attachment kind must be image or file.")
    if upload is None:
        raise ValidationError("File is required.")
    size = getattr(upload, "size", 0) or 0
    if size > CHAT_MAX_UPLOAD_BYTES:
        raise ValidationError("File must be 5 MB or smaller.")
    content_type = getattr(upload, "content_type", "") or ""
    if kind == ChatMessageKind.IMAGE and content_type not in ALLOWED_IMAGE_TYPES:
        raise ValidationError("Use JPEG, PNG, or WebP images.")
    if kind == ChatMessageKind.FILE and content_type not in ALLOWED_FILE_TYPES:
        raise ValidationError("Unsupported document type.")
    reply = _validate_reply(thread, reply_to_id)
    return ChatMessage.objects.create(
        thread=thread,
        sender=sender,
        kind=kind,
        body=(body or "").strip() or (getattr(upload, "name", "") or "attachment"),
        attachment=upload,
        reply_to=reply,
        quote_body=(quote_body or "").strip() if reply is None else "",
        quote_from=(quote_from or "").strip() if reply is None else "",
    )
