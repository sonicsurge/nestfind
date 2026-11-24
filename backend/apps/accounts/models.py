import uuid

from django.conf import settings
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Role(models.TextChoices):
    SEEKER = "seeker", "Seeker"
    STUDENT = "student", "Student"
    POSTER = "poster", "Poster"
    SCOUT = "scout", "Scout"
    ADMIN = "admin", "Admin"


class PosterType(models.TextChoices):
    LANDLORD = "landlord", "Landlord"
    AGENT = "agent", "Agent"


SIGNUP_ROLES = frozenset({Role.SEEKER, Role.STUDENT, Role.POSTER})

REGISTER_ACCEPTED_DETAIL = (
    "If this email can be registered, you can sign in once the account is ready."
)


def privilege_invariant_errors(
    *,
    role: str,
    is_staff: bool,
    is_superuser: bool,
) -> list[str]:
    """Return human-readable violations of the admin/staff/superuser invariant."""
    errors: list[str] = []
    admin_role = role == Role.ADMIN
    if admin_role != bool(is_staff):
        errors.append("role=admin if and only if is_staff=True.")
    if is_superuser and not (admin_role and is_staff):
        errors.append("Superuser accounts must have role=admin and is_staff=True.")
    return errors


def assert_privilege_invariant(*, role: str, is_staff: bool, is_superuser: bool) -> None:
    errors = privilege_invariant_errors(
        role=role, is_staff=is_staff, is_superuser=is_superuser
    )
    if errors:
        raise ValidationError(errors)


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        extra_fields.setdefault("role", Role.SEEKER)
        assert_privilege_invariant(
            role=extra_fields.get("role", Role.SEEKER),
            is_staff=bool(extra_fields.get("is_staff", False)),
            is_superuser=bool(extra_fields.get("is_superuser", False)),
        )
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("role", Role.ADMIN)
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields.get("role") != Role.ADMIN:
            raise ValueError("Superuser must have role=admin")
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.SEEKER)
    poster_type = models.CharField(
        max_length=20,
        choices=PosterType.choices,
        blank=True,
        null=True,
    )
    is_verified_poster = models.BooleanField(default=False)
    is_student_verified = models.BooleanField(default=False)
    university = models.ForeignKey(
        "universities.University",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="users",
    )
    phone = models.CharField(max_length=32, blank=True)
    auth_version = models.PositiveIntegerField(default=1)
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS: list[str] = []

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    (Q(role=Role.ADMIN) & Q(is_staff=True))
                    | (~Q(role=Role.ADMIN) & Q(is_staff=False))
                ),
                name="accounts_user_admin_iff_staff",
            ),
            models.CheckConstraint(
                condition=(
                    Q(is_superuser=False)
                    | (Q(role=Role.ADMIN) & Q(is_staff=True))
                ),
                name="accounts_user_superuser_requires_admin_staff",
            ),
        ]

    def __str__(self) -> str:
        return self.email

    def clean(self) -> None:
        super().clean()
        assert_privilege_invariant(
            role=self.role,
            is_staff=bool(self.is_staff),
            is_superuser=bool(self.is_superuser),
        )

    def save(self, *args, **kwargs):
        assert_privilege_invariant(
            role=self.role,
            is_staff=bool(self.is_staff),
            is_superuser=bool(self.is_superuser),
        )
        return super().save(*args, **kwargs)


class AdminCredentialEvent(models.Model):
    """Immutable record that a staff user changed or cleared a password."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="credential_events_made",
    )
    subject = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="credential_events_received",
    )
    action = models.CharField(max_length=32)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise RuntimeError("Credential events are immutable.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise RuntimeError("Credential events are immutable.")
