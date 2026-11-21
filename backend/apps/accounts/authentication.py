"""JWT helpers with server-checked per-user session invalidation."""

from __future__ import annotations

import binascii
import json

import jwt
from jwt.exceptions import InvalidTokenError as PyJWTInvalidTokenError
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import (
    AuthenticationFailed,
    InvalidToken,
    TokenError,
)
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken, UntypedToken

from .models import User

# Reject absurd token payloads before they burn CPU or inflate logs (NF-SEC-028).
MAX_JWT_CHARS = 8_192
MAX_JWT_HEADER_NESTING = 4


def _json_nesting_depth(value, depth: int = 0) -> int:
    if isinstance(value, dict):
        if not value:
            return depth + 1
        return max(_json_nesting_depth(v, depth + 1) for v in value.values())
    if isinstance(value, list):
        if not value:
            return depth + 1
        return max(_json_nesting_depth(v, depth + 1) for v in value)
    return depth


def assert_bounded_jwt(raw_token) -> str:
    """Raise InvalidToken for empty, oversized, or deeply nested compact JWTs."""
    if raw_token is None:
        raise InvalidToken("Token is invalid or expired.")
    if isinstance(raw_token, bytes):
        try:
            token = raw_token.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise InvalidToken("Token is invalid or expired.") from exc
    else:
        token = str(raw_token)
    if not token or len(token) > MAX_JWT_CHARS:
        raise InvalidToken("Token is invalid or expired.")
    parts = token.split(".")
    if len(parts) != 3 or any(not part for part in parts):
        raise InvalidToken("Token is invalid or expired.")
    try:
        header = jwt.get_unverified_header(token)
    except (PyJWTInvalidTokenError, ValueError, KeyError, binascii.Error) as exc:
        raise InvalidToken("Token is invalid or expired.") from exc
    if _json_nesting_depth(header) > MAX_JWT_HEADER_NESTING:
        raise InvalidToken("Token is invalid or expired.")
    # Bound nested JSON in the payload segment without verifying the signature.
    try:
        payload_segment = parts[1]
        # jwt.utils.base64url_decode is available; pad manually for stdlib.
        padded = payload_segment + "=" * (-len(payload_segment) % 4)
        raw_payload = binascii.a2b_base64(padded.translate(str.maketrans("-_", "+/")))
        if len(raw_payload) > MAX_JWT_CHARS:
            raise InvalidToken("Token is invalid or expired.")
        payload = json.loads(raw_payload.decode("utf-8"))
    except (ValueError, binascii.Error, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise InvalidToken("Token is invalid or expired.") from exc
    if _json_nesting_depth(payload) > MAX_JWT_HEADER_NESTING:
        raise InvalidToken("Token is invalid or expired.")
    return token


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
    def get_validated_token(self, raw_token):
        try:
            assert_bounded_jwt(raw_token)
            return super().get_validated_token(raw_token)
        except (InvalidToken, TokenError, PyJWTInvalidTokenError, AuthenticationFailed):
            raise
        except Exception as exc:  # pragma: no cover - defensive NF-SEC-028 bound
            raise InvalidToken("Token is invalid or expired.") from exc

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        if validated_token.get("av") != user.auth_version:
            raise AuthenticationFailed("This session has been revoked.")
        return user


class VersionedTokenRefreshSerializer(TokenRefreshSerializer):
    """Reject pre-reset refresh tokens before returning a new access token."""

    def validate(self, attrs):
        raw = attrs.get("refresh")
        try:
            assert_bounded_jwt(raw)
            # Touch UntypedToken so SimpleJWT/PyJWT decode errors surface as InvalidToken.
            UntypedToken(raw)
            _assert_current_auth_version(VersionedRefreshToken(raw))
            return super().validate(attrs)
        except (InvalidToken, TokenError, AuthenticationFailed, PyJWTInvalidTokenError) as exc:
            raise InvalidToken("Token is invalid or expired.") from exc
        except Exception as exc:  # pragma: no cover - defensive NF-SEC-028 bound
            raise InvalidToken("Token is invalid or expired.") from exc
