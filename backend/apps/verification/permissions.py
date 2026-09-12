from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class IsPoster(BasePermission):
    message = "Only poster accounts can access verification."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == Role.POSTER
        )
