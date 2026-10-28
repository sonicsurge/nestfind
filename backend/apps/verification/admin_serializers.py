from rest_framework import serializers

from apps.verification.models import (
    MANUAL_REVIEW_ATTESTATION_KEYS,
    VerificationApplication,
)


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
            "assurance_level",
            "reviewer_attestation",
            "attested_at",
        )


class AdminVerificationApproveSerializer(serializers.Serializer):
    attestation = serializers.DictField()

    def validate_attestation(self, value):
        if set(value) != set(MANUAL_REVIEW_ATTESTATION_KEYS) or not all(
            value.get(key) is True for key in MANUAL_REVIEW_ATTESTATION_KEYS
        ):
            raise serializers.ValidationError(
                "Complete every manual identity-review attestation item."
            )
        return {key: True for key in MANUAL_REVIEW_ATTESTATION_KEYS}


class AdminVerificationRejectSerializer(serializers.Serializer):
    notes = serializers.CharField(min_length=3, max_length=2000)


class AdminVerificationRevokeSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=3, max_length=2000)
