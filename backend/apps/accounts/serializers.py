from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.db.models import F
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import serializers

from .login_grants import issue_grant, send_login_link_email
from .models import SIGNUP_ROLES, PosterType, Role, User
from .throttles import reset_login_counter


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "role",
            "poster_type",
            "is_verified_poster",
            "is_student_verified",
            "university_id",
            "phone",
            "created_at",
        )
        read_only_fields = fields


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(choices=[(r.value, r.label) for r in Role if r in SIGNUP_ROLES])
    poster_type = serializers.ChoiceField(
        choices=PosterType.choices,
        required=False,
        allow_null=True,
    )
    phone = serializers.CharField(required=False, allow_blank=True, max_length=32)

    def validate_email(self, value: str) -> str:
        # Uniqueness is handled in the view so new/duplicate emails share one 202.
        return value.lower().strip()

    def validate(self, attrs):
        role = attrs["role"]
        if role not in SIGNUP_ROLES:
            raise serializers.ValidationError(
                {"role": "Scout and Admin accounts cannot self-register."}
            )
        poster_type = attrs.get("poster_type")
        if role == Role.POSTER:
            if not poster_type:
                raise serializers.ValidationError(
                    {"poster_type": "Poster registration requires poster_type."}
                )
        elif poster_type:
            raise serializers.ValidationError(
                {"poster_type": "poster_type is only valid for poster accounts."}
            )
        candidate = User(
            email=attrs["email"],
            role=role,
            poster_type=poster_type,
            phone=attrs.get("phone", "") or "",
        )
        # Pass user context so UserAttributeSimilarityValidator applies (NF-SEC-045).
        validate_password(attrs["password"], user=candidate)
        return attrs

    def create(self, validated_data):
        return User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data["role"],
            poster_type=validated_data.get("poster_type"),
            phone=validated_data.get("phone", ""),
        )


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        email = attrs["email"].lower().strip()
        password = attrs["password"]
        user = authenticate(
            request=self.context.get("request"),
            username=email,
            password=password,
        )
        if user is None:
            raise serializers.ValidationError("Invalid email or password.")
        if not user.is_active:
            raise serializers.ValidationError("This account is inactive.")
        attrs["user"] = user
        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(write_only=True, min_length=8)

    def validate(self, attrs):
        try:
            uid = force_str(urlsafe_base64_decode(attrs["uid"]))
            user = User.objects.get(pk=uid)
        except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
            raise serializers.ValidationError("Invalid reset link.") from exc
        if not default_token_generator.check_token(user, attrs["token"]):
            raise serializers.ValidationError("Invalid or expired reset token.")
        validate_password(attrs["password"], user=user)
        attrs["user"] = user
        return attrs

    def save(self, **kwargs):
        user = self.validated_data["user"]
        with transaction.atomic():
            user.set_password(self.validated_data["password"])
            user.auth_version = F("auth_version") + 1
            user.save(update_fields=["password", "auth_version"])
            user.refresh_from_db(fields=["auth_version"])
        # PR-9.61 / NF-SEC-065 (ADR-018 option 1): a successful reset is the
        # owner's recovery path, so it lifts the per-account login back-off.
        reset_login_counter(user.email)
        # PR-9.68 (ADR-018 amendment, B-1 + B-3): single-use owner grants so the
        # owner can log in even if an attacker keeps re-arming the back-off.
        self.login_grace = issue_grant(user, "grace")
        send_login_link_email(user, issue_grant(user, "link"))
        return user


class ErasureSerializer(serializers.Serializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    confirm = serializers.BooleanField()

    def validate(self, attrs):
        user = self.context["request"].user
        if attrs["confirm"] is not True:
            raise serializers.ValidationError({"confirm": "Explicit destructive confirmation is required."})
        if not user.check_password(attrs["password"]):
            raise serializers.ValidationError({"password": "Current password is incorrect."})
        return attrs


def make_password_reset_uid(user: User) -> str:
    return urlsafe_base64_encode(force_bytes(user.pk))
