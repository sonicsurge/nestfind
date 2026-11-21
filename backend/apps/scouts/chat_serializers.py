from decimal import Decimal

from rest_framework import serializers

from apps.scouts.chat_services import (
    CHAT_MAX_BODY_CHARS,
    CHAT_MAX_LOCATION_LABEL_CHARS,
)
from apps.scouts.models import ChatMessage, ChatMessageKind, ChatQuoteSourceType


class ChatMessageSerializer(serializers.ModelSerializer):
    sender_email = serializers.EmailField(source="sender.email", read_only=True)
    quote = serializers.SerializerMethodField()
    has_attachment = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = (
            "id",
            "kind",
            "body",
            "sender",
            "sender_email",
            "quote",
            "has_attachment",
            "lat",
            "lng",
            "location_label",
            "created_at",
        )
        read_only_fields = fields

    def get_has_attachment(self, obj: ChatMessage) -> bool:
        return bool(obj.attachment)

    def get_quote(self, obj: ChatMessage) -> dict | None:
        parent = obj.reply_to
        if parent is not None:
            return {
                "source_type": ChatQuoteSourceType.CHAT_MESSAGE,
                "state": "available",
                "body": parent.body,
                "actor_email": parent.sender.email if parent.sender_id else None,
                "kind": parent.kind,
            }
        stage_log = obj.quoted_stage_log
        if stage_log is not None:
            return {
                "source_type": ChatQuoteSourceType.STAGE_LOG,
                "state": "available",
                "body": stage_log.notes,
                "actor_email": (
                    stage_log.updated_by.email if stage_log.updated_by_id else None
                ),
                "kind": "stage_update",
            }
        if not obj.quote_source_type:
            return None
        return {
            "source_type": obj.quote_source_type,
            "state": "unavailable",
            "body": "",
            "actor_email": None,
            "kind": "",
        }


class ChatTextCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=[ChatMessageKind.TEXT, ChatMessageKind.LOCATION],
        default=ChatMessageKind.TEXT,
        required=False,
    )
    body = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=CHAT_MAX_BODY_CHARS,
    )
    quote_source_type = serializers.ChoiceField(
        choices=ChatQuoteSourceType.choices, required=False, allow_blank=True, default=""
    )
    quote_source_id = serializers.UUIDField(required=False, allow_null=True)
    lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    location_label = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=CHAT_MAX_LOCATION_LABEL_CHARS,
    )

    def validate_lat(self, value):
        if value is None:
            return value
        if value < Decimal("-90") or value > Decimal("90"):
            raise serializers.ValidationError("Latitude must be between -90 and 90.")
        return value

    def validate_lng(self, value):
        if value is None:
            return value
        if value < Decimal("-180") or value > Decimal("180"):
            raise serializers.ValidationError("Longitude must be between -180 and 180.")
        return value

    def validate(self, attrs):
        retired = {"reply_to", "quote_body", "quote_from"}.intersection(
            self.initial_data.keys()
        )
        if retired:
            raise serializers.ValidationError(
                "Use quote_source_type and quote_source_id for an attributed quote."
            )
        return attrs


class ChatAttachmentCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=[ChatMessageKind.IMAGE, ChatMessageKind.FILE]
    )
    body = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
        max_length=CHAT_MAX_BODY_CHARS,
    )
    quote_source_type = serializers.ChoiceField(
        choices=ChatQuoteSourceType.choices, required=False, allow_blank=True, default=""
    )
    quote_source_id = serializers.UUIDField(required=False, allow_null=True)
    file = serializers.FileField()

    def validate(self, attrs):
        retired = {"reply_to", "quote_body", "quote_from"}.intersection(
            self.initial_data.keys()
        )
        if retired:
            raise serializers.ValidationError(
                "Use quote_source_type and quote_source_id for an attributed quote."
            )
        return attrs
