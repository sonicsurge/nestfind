from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class IsSeekerOrStudent(BasePermission):
    message = "Only seeker or student accounts can access briefs."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) in (Role.SEEKER, Role.STUDENT)
        )


class IsScout(BasePermission):
    message = "Only scout accounts can access this resource."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and getattr(user, "role", None) == Role.SCOUT
        )
