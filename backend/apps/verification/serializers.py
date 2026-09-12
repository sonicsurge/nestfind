from django.conf import settings
from rest_framework import serializers

from apps.verification.models import VerificationApplication, VerificationStatus

ALLOWED_CONTENT_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/webp",
        "application/pdf",
    }
)


def _validate_upload(upload) -> None:
    max_bytes = settings.VERIFICATION_MAX_UPLOAD_BYTES
    if upload.size > max_bytes:
        raise serializers.ValidationError(
            f"File too large (max {max_bytes // (1024 * 1024)} MB)."
        )
    content_type = getattr(upload, "content_type", None) or ""
    if content_type and content_type not in ALLOWED_CONTENT_TYPES:
        raise serializers.ValidationError(
            "Unsupported file type. Use JPEG, PNG, WebP, or PDF."
        )


class VerificationApplySerializer(serializers.Serializer):
    id_front = serializers.FileField()
    id_back = serializers.FileField()
    selfie = serializers.FileField()
    approval_letter = serializers.FileField(required=False, allow_null=True)

    def validate_id_front(self, value):
        _validate_upload(value)
        return value

    def validate_id_back(self, value):
        _validate_upload(value)
        return value

    def validate_selfie(self, value):
        _validate_upload(value)
        return value

    def validate_approval_letter(self, value):
        if value is not None:
            _validate_upload(value)
        return value

    def validate(self, attrs):
        user = self.context["request"].user
        if VerificationApplication.objects.filter(
            user=user, status=VerificationStatus.PENDING
        ).exists():
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "You already have a pending verification application."
                    ]
                }
            )

        latest = (
            VerificationApplication.objects.filter(user=user)
            .order_by("-created_at")
            .first()
        )
        letter = attrs.get("approval_letter")
        is_letter_upgrade = (
            user.is_verified_poster
            and not user.is_student_verified
            and letter is not None
        )

        if latest is None:
            return attrs

        if latest.status == VerificationStatus.REJECTED:
            return attrs

        if latest.status == VerificationStatus.APPROVED:
            if is_letter_upgrade:
                return attrs
            raise serializers.ValidationError(
                {
                    "non_field_errors": [
                        "You are already verified. Upload an approval letter "
                        "to apply for Student Verified."
                    ]
                }
            )

        return attrs

    def create(self, validated_data):
        user = self.context["request"].user
        return VerificationApplication.objects.create(user=user, **validated_data)


class VerificationStatusSerializer(serializers.Serializer):
    application_id = serializers.UUIDField(allow_null=True)
    status = serializers.CharField(allow_null=True)
    notes = serializers.CharField(allow_blank=True)
    has_approval_letter = serializers.BooleanField()
    reviewed_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField(allow_null=True)
    is_verified_poster = serializers.BooleanField()
    is_student_verified = serializers.BooleanField()
    can_reapply = serializers.BooleanField()
