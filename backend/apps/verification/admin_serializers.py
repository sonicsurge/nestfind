from rest_framework import serializers

from apps.verification.models import VerificationApplication


class AdminVerificationListSerializer(serializers.ModelSerializer):
    poster_email = serializers.EmailField(source="user.email", read_only=True)
    has_approval_letter = serializers.BooleanField(read_only=True)
    has_id_front = serializers.SerializerMethodField()
    has_id_back = serializers.SerializerMethodField()
    has_selfie = serializers.SerializerMethodField()

    class Meta:
        model = VerificationApplication
        fields = (
            "id",
            "poster_email",
            "status",
            "has_approval_letter",
            "has_id_front",
            "has_id_back",
            "has_selfie",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields

    def get_has_id_front(self, obj: VerificationApplication) -> bool:
        return bool(obj.id_front)

    def get_has_id_back(self, obj: VerificationApplication) -> bool:
        return bool(obj.id_back)

    def get_has_selfie(self, obj: VerificationApplication) -> bool:
        return bool(obj.selfie)


class AdminVerificationDetailSerializer(AdminVerificationListSerializer):
    reviewed_by_email = serializers.EmailField(
        source="reviewed_by.email", read_only=True, allow_null=True
    )

    class Meta(AdminVerificationListSerializer.Meta):
        fields = AdminVerificationListSerializer.Meta.fields + (
            "notes",
            "reviewed_by_email",
            "reviewed_at",
        )


class AdminVerificationRejectSerializer(serializers.Serializer):
    notes = serializers.CharField(min_length=3, max_length=2000)
