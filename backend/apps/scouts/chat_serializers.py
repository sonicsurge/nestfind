from rest_framework import serializers

from apps.scouts.models import ChatMessage, ChatMessageKind


class ChatMessageSerializer(serializers.ModelSerializer):
    sender_email = serializers.EmailField(source="sender.email", read_only=True)
    reply_to = serializers.SerializerMethodField()
    has_attachment = serializers.SerializerMethodField()

    class Meta:
        model = ChatMessage
        fields = (
            "id",
            "kind",
            "body",
            "sender",
            "sender_email",
            "reply_to",
            "has_attachment",
            "lat",
            "lng",
            "location_label",
            "created_at",
        )
        read_only_fields = fields

    def get_has_attachment(self, obj: ChatMessage) -> bool:
        return bool(obj.attachment)

    def get_reply_to(self, obj: ChatMessage) -> dict | None:
        parent = obj.reply_to
        if parent is None:
            return None
        return {
            "id": str(parent.id),
            "body": parent.body,
            "sender_email": parent.sender.email if parent.sender_id else None,
            "kind": parent.kind,
        }


class ChatTextCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=[ChatMessageKind.TEXT, ChatMessageKind.LOCATION],
        default=ChatMessageKind.TEXT,
        required=False,
    )
    body = serializers.CharField(required=False, allow_blank=True, default="")
    reply_to = serializers.UUIDField(required=False, allow_null=True)
    lat = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    lng = serializers.DecimalField(
        max_digits=9, decimal_places=6, required=False, allow_null=True
    )
    location_label = serializers.CharField(
        required=False, allow_blank=True, default=""
    )


class ChatAttachmentCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(
        choices=[ChatMessageKind.IMAGE, ChatMessageKind.FILE]
    )
    body = serializers.CharField(required=False, allow_blank=True, default="")
    reply_to = serializers.UUIDField(required=False, allow_null=True)
    file = serializers.FileField()
