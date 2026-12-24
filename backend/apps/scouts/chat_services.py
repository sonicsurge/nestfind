"""Scout-brief chat helpers (ADR-009)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.core.media import (
    CHAT_DOCUMENT_TYPES,
    IMAGE_TYPES,
    MediaValidationError,
    sanitise_private_image,
    validate_upload,
)
from apps.core.reservations import (
    chat_byte_reservation,
    persistence_checkpoint,
    store_reserved_upload,
)
from apps.scouts.models import (
    ChatMessage,
    ChatMessageKind,
    ChatQuoteSourceType,
    ChatThread,
    ScoutBrief,
    ScoutStageLog,
)

CHAT_MAX_UPLOAD_BYTES = 5 * 1024 * 1024
CHAT_MAX_BODY_CHARS = 2000
CHAT_MAX_LOCATION_LABEL_CHARS = 120
CHAT_MAX_POLL_PAGE = 100
CHAT_MAX_MESSAGES_PER_BRIEF = 5000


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


def parse_poll_cursor(after_id) -> uuid.UUID | None:
    """Return a UUID cursor or raise ValidationError for malformed input."""
    if after_id is None or after_id == "":
        return None
    try:
        return uuid.UUID(str(after_id))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError("Malformed chat cursor.") from exc


def clamp_poll_limit(raw_limit) -> int:
    """Enforce poll page ≤ 100; reject oversized explicit limits."""
    if raw_limit is None or raw_limit == "":
        return CHAT_MAX_POLL_PAGE
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Malformed chat page size.") from exc
    if limit < 1 or limit > CHAT_MAX_POLL_PAGE:
        raise ValidationError("Chat page size must be between 1 and 100.")
    return limit


def list_messages(
    thread: ChatThread,
    *,
    brief: ScoutBrief | None = None,
    caller=None,
    after_id=None,
    limit: int = CHAT_MAX_POLL_PAGE,
):
    """Return messages for the thread, filtered by caller role.

    PR-9.60: when the caller is the currently assigned scout (not the client),
    messages are capped to those created on or after brief.scout_assigned_at.
    The client always sees the full history.  Pass ``brief`` explicitly so the
    caller can supply the already-loaded ScoutBrief and avoid a second DB hit.
    """
    page = min(max(int(limit), 1), CHAT_MAX_POLL_PAGE)
    qs = thread.messages.select_related(
        "sender",
        "reply_to",
        "reply_to__sender",
        "quoted_stage_log",
        "quoted_stage_log__updated_by",
    )

    # Apply scout history cap: if the caller is the assigned scout (not the
    # client) and scout_assigned_at is set, hide pre-assignment messages.
    if caller is not None and brief is not None:
        if (
            brief.assigned_scout_id is not None
            and brief.assigned_scout_id == getattr(caller, "id", None)
            and brief.assigned_scout_id != brief.client_id
            and brief.scout_assigned_at is not None
        ):
            qs = qs.filter(created_at__gte=brief.scout_assigned_at)

    cursor = parse_poll_cursor(after_id)
    if cursor is not None:
        try:
            anchor = thread.messages.get(pk=cursor)
        except ChatMessage.DoesNotExist as exc:
            raise ValidationError("Malformed chat cursor.") from exc
        qs = qs.filter(created_at__gt=anchor.created_at)
    return qs.order_by("created_at")[:page]


def _message_count_or_raise(thread_id) -> None:
    count = ChatMessage.objects.filter(thread_id=thread_id).count()
    if count >= CHAT_MAX_MESSAGES_PER_BRIEF:
        raise ValidationError(
            f"This brief already has the maximum of {CHAT_MAX_MESSAGES_PER_BRIEF} messages."
        )


def _persist_message(thread: ChatThread, **fields) -> ChatMessage:
    with transaction.atomic():
        ChatThread.objects.select_for_update().get(pk=thread.pk)
        _message_count_or_raise(thread.pk)
        persistence_checkpoint()
        return ChatMessage.objects.create(thread=thread, **fields)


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


def _validate_coordinates(lat, lng) -> tuple[Decimal, Decimal]:
    try:
        lat_d = Decimal(str(lat))
        lng_d = Decimal(str(lng))
    except Exception as exc:
        raise ValidationError("lat and lng must be valid numbers.") from exc
    if lat_d < Decimal("-90") or lat_d > Decimal("90"):
        raise ValidationError("Latitude must be between -90 and 90.")
    if lng_d < Decimal("-180") or lng_d > Decimal("180"):
        raise ValidationError("Longitude must be between -180 and 180.")
    return lat_d, lng_d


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
    if len(text) > CHAT_MAX_BODY_CHARS:
        raise ValidationError(
            f"Message body must be {CHAT_MAX_BODY_CHARS} characters or fewer."
        )
    quote_source = _resolve_quote_source(
        thread, source_type=quote_source_type, source_id=quote_source_id
    )
    return _persist_message(
        thread,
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
    lat_d, lng_d = _validate_coordinates(lat, lng)
    location_label = (label or "").strip()
    if len(location_label) > CHAT_MAX_LOCATION_LABEL_CHARS:
        raise ValidationError(
            f"Location label must be {CHAT_MAX_LOCATION_LABEL_CHARS} characters or fewer."
        )
    quote_source = _resolve_quote_source(
        thread, source_type=quote_source_type, source_id=quote_source_id
    )
    return _persist_message(
        thread,
        sender=sender,
        kind=ChatMessageKind.LOCATION,
        body=location_label,
        location_label=location_label,
        lat=lat_d,
        lng=lng_d,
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
    caption = (body or "").strip()
    if len(caption) > CHAT_MAX_BODY_CHARS:
        raise ValidationError(
            f"Message body must be {CHAT_MAX_BODY_CHARS} characters or fewer."
        )
    try:
        validate_upload(
            upload,
            allowed_types=IMAGE_TYPES if kind == ChatMessageKind.IMAGE else CHAT_DOCUMENT_TYPES,
        )
    except MediaValidationError as exc:
        raise ValidationError(str(exc)) from exc
    quote_source = _resolve_quote_source(
        thread, source_type=quote_source_type, source_id=quote_source_id
    )
    # Do not persist the client-supplied original filename in message body.
    default_body = "image" if kind == ChatMessageKind.IMAGE else "attachment"
    # Sanitise image attachments before computing the quota reservation so that
    # the reservation reflects the bytes that will actually be stored (ADR-011
    # amendment PR-9.62).  The sanitised output is bounded by the per-file limit;
    # oversized output is refused here with MediaValidationError.
    if kind == ChatMessageKind.IMAGE:
        try:
            upload = sanitise_private_image(upload)
        except MediaValidationError as exc:
            raise ValidationError(str(exc)) from exc
    # Reserve the sanitised size for images; original size for documents.
    additional = int(getattr(upload, "size", 0) or 0)
    try:
        with chat_byte_reservation(
            sender=sender, brief=thread.brief, additional=additional
        ) as session:
            message = ChatMessage(
                thread=thread,
                sender=sender,
                kind=kind,
                body=caption or default_body,
                **quote_source,
            )
            store_reserved_upload(session, message, "attachment", upload)
            with transaction.atomic():
                ChatThread.objects.select_for_update().get(pk=thread.pk)
                _message_count_or_raise(thread.pk)
                persistence_checkpoint()
                message.save()
            return message
    except MediaValidationError as exc:
        raise ValidationError(str(exc)) from exc
