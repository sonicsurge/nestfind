"""Admin password changes revoke JWT families (ADR-006)."""

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.admin import NestfindAdminPasswordChangeForm, UserCreationForm
from apps.accounts.models import AdminCredentialEvent, Role, User
from apps.accounts.views import tokens_for_user


@pytest.mark.django_db
def test_admin_change_form_does_not_render_the_hash():
    user = User.objects.create_user(email="hash@example.com", password="StrongPass123!")
    form = UserCreationForm  # silence unused in case of import reorder
    assert form
    html = str(NestfindAdminPasswordChangeForm(user))
    assert user.password not in html
    change = __import__(
        "apps.accounts.admin", fromlist=["UserChangeForm"]
    ).UserChangeForm(instance=user)
    rendered = str(change["password"])
    assert user.password not in rendered
    assert "not shown" in rendered


@pytest.mark.django_db
def test_admin_creation_rejects_a_weak_password():
    form = UserCreationForm(
        data={
            "email": "weak-admin@example.com",
            "role": Role.ADMIN,
            "is_staff": True,
            "is_superuser": True,
            "password1": "password",
            "password2": "password",
        }
    )
    assert not form.is_valid()
    with pytest.raises(ValidationError):
        validate_password("password")


@pytest.mark.django_db
def test_admin_password_change_revokes_existing_tokens():
    staff = User.objects.create_superuser(email="staff@example.com", password="StrongPass123!")
    subject = User.objects.create_user(email="subject@example.com", password="StrongPass123!")
    tokens = tokens_for_user(subject)
    client = Client()
    assert client.login(email="staff@example.com", password="StrongPass123!")
    url = reverse("admin:auth_user_password_change", args=[subject.pk])
    response = client.post(
        url,
        {"password1": "BetterPass456!", "password2": "BetterPass456!"},
    )
    assert response.status_code in (200, 302)
    subject.refresh_from_db()
    assert subject.auth_version == 2
    assert AdminCredentialEvent.objects.filter(subject=subject, actor=staff).exists()
    api = APIClient()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    me = api.get(reverse("auth-me"))
    assert me.status_code == 401
