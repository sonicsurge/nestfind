"""JWT helpers with server-checked per-user session invalidation."""

from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from .models import User


class VersionedRefreshToken(RefreshToken):
    """Carry the user's incrementing auth version in every token family."""

    @classmethod
    def for_user(cls, user):
        token = super().for_user(user)
        token["av"] = user.auth_version
        return token


def _assert_current_auth_version(token) -> User:
    try:
        user = User.objects.get(pk=token["user_id"])
    except User.DoesNotExist as exc:
        raise InvalidToken("User no longer exists.") from exc
    if not user.is_active or token.get("av") != user.auth_version:
        raise InvalidToken("This session has been revoked.")
    return user


class VersionedJWTAuthentication(JWTAuthentication):
    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if validated_token.get("av") != user.auth_version:
            raise AuthenticationFailed("This session has been revoked.")
        return user


class VersionedTokenRefreshSerializer(TokenRefreshSerializer):
    """Reject pre-reset refresh tokens before returning a new access token."""

    def validate(self, attrs):
        _assert_current_auth_version(VersionedRefreshToken(attrs["refresh"]))
        return super().validate(attrs)
