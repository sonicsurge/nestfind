from django.db import IntegrityError, transaction
from rest_framework import serializers

from apps.core.media import (
    VERIFICATION_IMAGE_TYPES,
    VERIFICATION_TYPES,
    MediaValidationError,
    sanitise_private_image,
    validate_upload,
)
from apps.core.reservations import store_reserved_upload, verification_byte_reservation
from apps.verification.models import VerificationApplication, VerificationStatus


def _validate_upload(upload, *, allowed_types) -> None:
    try:
        validate_upload(upload, allowed_types=allowed_types)
    except MediaValidationError as exc:
        raise serializers.ValidationError(str(exc)) from exc


class VerificationApplySerializer(serializers.Serializer):
    id_front = serializers.FileField()
    id_back = serializers.FileField()
    selfie = serializers.FileField()
    approval_letter = serializers.FileField(required=False, allow_null=True)

    def validate_id_front(self, value):
        _validate_upload(value, allowed_types=VERIFICATION_TYPES)
        return value

    def validate_id_back(self, value):
        _validate_upload(value, allowed_types=VERIFICATION_TYPES)
        return value

    def validate_selfie(self, value):
        _validate_upload(value, allowed_types=VERIFICATION_IMAGE_TYPES)
        return value

    def validate_approval_letter(self, value):
        if value is not None:
            _validate_upload(value, allowed_types=VERIFICATION_TYPES)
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
            pass
        elif latest.status in (VerificationStatus.REJECTED, VerificationStatus.REVOKED):
            pass
        elif latest.status == VerificationStatus.APPROVED:
            if not is_letter_upgrade:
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
        fields = ("id_front", "id_back", "selfie", "approval_letter")
        # Sanitise image uploads before computing the quota reservation so that
        # the reservation reflects the bytes that will actually be stored
        # (ADR-011 amendment PR-9.62).  The sanitised output is bounded by the
        # per-file limit; an oversized output raises MediaValidationError here.
        sanitised: dict[str, object] = {}
        for key in fields:
            upload = validated_data.get(key)
            if upload is None:
                sanitised[key] = None
                continue
            ct = (getattr(upload, "content_type", "") or "").lower().strip()
            if ct in VERIFICATION_IMAGE_TYPES:
                try:
                    sanitised[key] = sanitise_private_image(upload)
                except MediaValidationError as exc:
                    raise serializers.ValidationError(
                        {"non_field_errors": [str(exc)]}
                    ) from exc
            else:
                sanitised[key] = upload
        # Reserve the sanitised sizes; PDFs/documents use their original sizes.
        additional = sum(
            int(getattr(sanitised.get(key), "size", 0) or 0)
            for key in fields
            if sanitised.get(key) is not None
        )
        try:
            with verification_byte_reservation(user, additional) as session:
                instance = VerificationApplication(user=user)
                for key in fields:
                    upload = sanitised.get(key)
                    if upload is None:
                        continue
                    store_reserved_upload(session, instance, key, upload)
                try:
                    with transaction.atomic():
                        instance.save()
                except IntegrityError as exc:
                    raise serializers.ValidationError(
                        {
                            "non_field_errors": [
                                "You already have a pending verification application."
                            ]
                        }
                    ) from exc
                return instance
        except MediaValidationError as exc:
            raise serializers.ValidationError({"non_field_errors": [str(exc)]}) from exc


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
