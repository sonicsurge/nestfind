from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import F, ProtectedError
from rest_framework import status
from rest_framework.exceptions import Throttled
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.views import TokenRefreshView

from .authentication import (
    VersionedRefreshToken,
    VersionedTokenRefreshSerializer,
    assert_bounded_jwt,
)
from .models import REGISTER_ACCEPTED_DETAIL, User
from .serializers import (
    ErasureSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
    make_password_reset_uid,
)
from .throttles import (
    LoginAccountThrottle,
    LoginIPThrottle,
    PasswordResetConfirmIPThrottle,
    PasswordResetIdentifierThrottle,
    PasswordResetIPThrottle,
    RegisterIPThrottle,
    record_login_failure,
    reset_login_counter,
)


def tokens_for_user(user: User) -> dict:
    refresh = VersionedRefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": UserSerializer(user).data,
    }


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [RegisterIPThrottle]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # Reject scout/admin if smuggled past ChoiceField
        role = serializer.validated_data["role"]
        if role in ("scout", "admin"):
            return Response(
                {"role": ["Scout and Admin accounts cannot self-register."]},
                status=status.HTTP_400_BAD_REQUEST,
            )
        email = serializer.validated_data["email"]
        # Same 202 body for new and duplicate emails — no tokens, no auto-login.
        if not User.objects.filter(email__iexact=email).exists():
            serializer.save()
        return Response(
            {"detail": REGISTER_ACCEPTED_DETAIL},
            status=status.HTTP_202_ACCEPTED,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    # LoginAccountThrottle checks for an active per-account back-off window.
    # LoginIPThrottle limits the overall request rate from one IP (ADR-006 / PR-9.32).
    throttle_classes = [LoginIPThrottle, LoginAccountThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        email = str(request.data.get("email", "")).strip().lower()
        # PR-9.69 / NF-SEC-073: an owner grant that let the request past the
        # back-off is spent here, after every throttle passed and immediately
        # before the password is evaluated.  Losing the race is the same 429.
        grant = getattr(request, "_login_grant", None)
        if grant is not None and not self._consume_marked_grant(email, grant):
            raise Throttled()
        try:
            serializer.is_valid(raise_exception=True)
        except DRFValidationError:
            # PR-9.56 / NF-SEC-061: LoginAccountThrottle atomically pre-incremented
            # the fail counter before the password was evaluated (request._login_reserved
            # is set).  Calling record_login_failure here would double-count.  Only
            # fall back to it when the throttle did not run (blank email or unexpected
            # code path that left _login_reserved unset).
            if email and not getattr(request, "_login_reserved", False):
                record_login_failure(email)
            raise
        # Successful login: clear the failure counter so the account is no longer
        # in back-off and an attacker cannot see success/fail by watching the
        # back-off window expire.
        if email:
            reset_login_counter(email)
        return Response(tokens_for_user(serializer.validated_data["user"]))

    @staticmethod
    def _consume_marked_grant(email: str, grant) -> bool:
        try:
            from .login_grants import consume_grant

            user = User.objects.filter(email__iexact=email).only("pk", "auth_version").first()
            return bool(user and consume_grant(user, grant[0], grant[1]))
        except Exception:
            return False


class LogoutView(APIView):
    # Do not require a still-valid access token: logout must remain reachable
    # after auth_version bumps or access expiry (refresh body is authoritative).
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh:
            return Response(status=status.HTTP_204_NO_CONTENT)
        try:
            assert_bounded_jwt(refresh)
            token = VersionedRefreshToken(refresh)
            user_id = token.get("user_id")
            token.blacklist()
            if user_id:
                with transaction.atomic():
                    User.objects.filter(pk=user_id).update(
                        auth_version=F("auth_version") + 1
                    )
        except (TokenError, InvalidToken):
            pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(UserSerializer(request.user).data)


class ErasureView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ErasureSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        from apps.lifecycle.services import erase_account, record_blocked_erasure

        try:
            erase_account(request.user)
        except (PermissionError, ProtectedError, IntegrityError):
            # Do not reveal the nature or timing of a legal hold or integrity
            # conflict to an end user (ADR-017: never a 500). Staff get a queue row.
            record_blocked_erasure(request.user)
            return Response(
                {"detail": "This request cannot be completed."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetIPThrottle, PasswordResetIdentifierThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].lower().strip()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            uid = make_password_reset_uid(user)
            token = default_token_generator.make_token(user)
            frontend = getattr(settings, "FRONTEND_URL", "http://localhost:3000")
            reset_url = f"{frontend}/password-reset/confirm?uid={uid}&token={token}"
            send_mail(
                subject="Nestfind password reset",
                message=(
                    f"Use this link to reset your password:\n\n{reset_url}\n\n"
                    "If you did not request this, ignore this email."
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
        return Response(
            {
                "detail": (
                    "If an account exists for that email, "
                    "password reset instructions have been sent."
                )
            }
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetConfirmIPThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        # The grace value is for the BFF only (it moves it into an httpOnly cookie).
        return Response(
            {
                "detail": "Password has been reset.",
                "login_grace": serializer.login_grace,
            }
        )


class RefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    serializer_class = VersionedTokenRefreshSerializer
