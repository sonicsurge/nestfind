"""Staff view of accounts held at the login back-off cap (PR-9.67 / NF-SEC-071)."""

from rest_framework import serializers, status
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from .throttles import list_cap_entries, lookup_cap


def _no_store(response: Response) -> Response:
    response["Cache-Control"] = "private, no-store"
    return response


class LoginCapListView(APIView):
    permission_classes = [IsAdminUser]

    def get(self, request):
        try:
            results = list_cap_entries()
        except Exception:
            return _no_store(
                Response(
                    {"detail": "Login cap data is temporarily unavailable."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            )
        return _no_store(Response({"results": results}))


class LoginCapLookupSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class LoginCapLookupView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        serializer = LoginCapLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        try:
            prefix, at_cap = lookup_cap(email)
        except Exception:
            return _no_store(
                Response(
                    {"detail": "Login cap data is temporarily unavailable."},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            )
        return _no_store(Response({"key_prefix": prefix, "at_cap": at_cap}))
