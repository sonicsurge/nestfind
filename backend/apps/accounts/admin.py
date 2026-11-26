import contextvars

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.contrib.auth.forms import AdminPasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.html import format_html

from .models import AdminCredentialEvent, Role, User, assert_privilege_invariant

_password_actor = contextvars.ContextVar("nestfind_password_actor", default=None)


class PasswordSummaryWidget(forms.Widget):
    def render(self, name, value, attrs=None, renderer=None):
        if not value or str(value).startswith("!"):
            text = "No usable password is set."
        else:
            text = "A password is set. The encoded hash is not shown."
        return format_html("<div>{}</div>", text)


class UserChangeForm(forms.ModelForm):
    password = forms.CharField(
        label="Password",
        required=False,
        widget=PasswordSummaryWidget,
    )

    class Meta:
        model = User
        fields = "__all__"

    def clean_password(self):
        return self.initial.get("password")

    def clean(self):
        cleaned = super().clean()
        try:
            assert_privilege_invariant(
                role=cleaned.get("role", self.instance.role),
                is_staff=bool(cleaned.get("is_staff", self.instance.is_staff)),
                is_superuser=bool(
                    cleaned.get("is_superuser", self.instance.is_superuser)
                ),
            )
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc
        return cleaned


class UserCreationForm(forms.ModelForm):
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput)
    password2 = forms.CharField(label="Password confirmation", widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("email", "role", "is_staff", "is_superuser")

    def clean(self):
        cleaned = super().clean()
        password1 = cleaned.get("password1")
        password2 = cleaned.get("password2")
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords do not match.")
        if password1:
            try:
                validate_password(password1)
            except ValidationError as exc:
                raise forms.ValidationError(exc.messages) from exc
        role = cleaned.get("role", Role.SEEKER)
        is_staff = bool(cleaned.get("is_staff", False))
        is_superuser = bool(cleaned.get("is_superuser", False))
        try:
            assert_privilege_invariant(
                role=role, is_staff=is_staff, is_superuser=is_superuser
            )
        except ValidationError as exc:
            raise forms.ValidationError(exc.messages) from exc
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class NestfindAdminPasswordChangeForm(AdminPasswordChangeForm):
    def save(self, commit=True):
        user = self.user
        user.set_password(self.cleaned_data["password1"])
        user.auth_version = int(user.auth_version or 0) + 1
        if commit:
            with transaction.atomic():
                user.save(update_fields=["password", "auth_version"])
                actor_id = getattr(self, "actor_id", None) or _password_actor.get()
                if actor_id:
                    AdminCredentialEvent.objects.create(
                        actor_id=actor_id,
                        subject=user,
                        action="password_set",
                    )
        return user


def _revoke_password(actor, user, action: str) -> None:
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=user.pk)
        locked.set_unusable_password()
        locked.auth_version = int(locked.auth_version or 0) + 1
        locked.save(update_fields=["password", "auth_version"])
        AdminCredentialEvent.objects.create(
            actor=actor,
            subject=locked,
            action=action,
        )


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    change_password_form = NestfindAdminPasswordChangeForm
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ("email",)
    list_display = ("email", "role", "poster_type", "is_staff", "is_active", "created_at")
    list_filter = ("role", "poster_type", "is_staff", "is_active")
    search_fields = ("email", "phone")
    readonly_fields = ("created_at", "id", "is_verified_poster", "is_student_verified")

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        (
            "Profile",
            {
                "fields": (
                    "role",
                    "poster_type",
                    "phone",
                    "university",
                    "is_verified_poster",
                    "is_student_verified",
                )
            },
        ),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("created_at", "last_login")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2", "role", "is_staff", "is_superuser"),
            },
        ),
    )

    filter_horizontal = ("groups", "user_permissions")
    actions = ("mark_passwords_unusable",)

    def user_change_password(self, request, id, form_url=""):
        token = _password_actor.set(request.user.pk)
        try:
            return super().user_change_password(request, id, form_url)
        finally:
            _password_actor.reset(token)

    @admin.action(description="Mark passwords unusable and revoke sessions")
    def mark_passwords_unusable(self, request, queryset):
        for user in queryset:
            _revoke_password(request.user, user, "password_unusable")
        self.message_user(request, "Selected passwords are unusable and sessions were revoked.")
