from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from .authentication import VersionedRefreshToken, VersionedTokenRefreshSerializer
from .models import User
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
    PasswordResetConfirmIPThrottle,
    PasswordResetIdentifierThrottle,
    PasswordResetIPThrottle,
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
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "register"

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
        user = serializer.save()
        return Response(tokens_for_user(user), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        return Response(tokens_for_user(serializer.validated_data["user"]))


class LogoutView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        refresh = request.data.get("refresh")
        if not refresh:
            return Response(status=status.HTTP_204_NO_CONTENT)
        try:
            token = RefreshToken(refresh)
            token.blacklist()
        except TokenError:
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
        from apps.lifecycle.services import erase_account

        try:
            erase_account(request.user)
        except PermissionError:
            # Do not reveal the nature or timing of a legal hold to an end user.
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
        return Response({"detail": "Password has been reset."})


class RefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    serializer_class = VersionedTokenRefreshSerializer
