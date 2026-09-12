from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class IsPoster(BasePermission):
    message = "Only poster accounts can manage listings."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == Role.POSTER
        )


class IsVerifiedPoster(BasePermission):
    message = "Only verified posters can submit listings."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == Role.POSTER
            and getattr(user, "is_verified_poster", False)
        )
