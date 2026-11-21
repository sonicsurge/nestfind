from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.core.exceptions import ValidationError

from .models import Role, User, assert_privilege_invariant


class UserChangeForm(forms.ModelForm):
    class Meta:
        model = User
        fields = "__all__"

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


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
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
