import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import Role, User
from apps.accounts.serializers import make_password_reset_uid


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    original_rates = dict(SimpleRateThrottle.THROTTLE_RATES)
    yield
    cache.clear()
    SimpleRateThrottle.THROTTLE_RATES = original_rates


def _set_throttle_rates(settings, **rates):
    """Lower scoped rates for tests; DRF caches rates on SimpleRateThrottle."""
    merged = {
        **settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {}),
        **rates,
    }
    settings.REST_FRAMEWORK = {
        **settings.REST_FRAMEWORK,
        "DEFAULT_THROTTLE_RATES": merged,
    }
    api_settings.reload()
    SimpleRateThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES


@pytest.mark.django_db
class TestRegister:
    def test_register_seeker(self, api_client):
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": "seeker@example.com",
                "password": "StrongPass123!",
                "role": "seeker",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert "access" in response.data
        assert "refresh" in response.data
        assert response.data["user"]["role"] == Role.SEEKER
        assert User.objects.filter(email="seeker@example.com").exists()

    def test_register_student(self, api_client):
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": "student@example.com",
                "password": "StrongPass123!",
                "role": "student",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["user"]["role"] == Role.STUDENT

    def test_register_poster(self, api_client):
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": "poster@example.com",
                "password": "StrongPass123!",
                "role": "poster",
                "poster_type": "landlord",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["user"]["role"] == Role.POSTER
        assert response.data["user"]["poster_type"] == "landlord"

    def test_reject_scout_self_signup(self, api_client):
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": "scout@example.com",
                "password": "StrongPass123!",
                "role": "scout",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.filter(email="scout@example.com").exists()

    def test_reject_admin_self_signup(self, api_client):
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": "admin@example.com",
                "password": "StrongPass123!",
                "role": "admin",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.filter(email="admin@example.com").exists()


@pytest.mark.django_db
class TestLoginRefreshMe:
    def test_login_refresh_and_me(self, api_client):
        User.objects.create_user(
            email="user@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        login = api_client.post(
            reverse("auth-login"),
            {"email": "user@example.com", "password": "StrongPass123!"},
            format="json",
        )
        assert login.status_code == status.HTTP_200_OK
        access = login.data["access"]
        refresh = login.data["refresh"]

        refresh_resp = api_client.post(
            reverse("auth-refresh"),
            {"refresh": refresh},
            format="json",
        )
        assert refresh_resp.status_code == status.HTTP_200_OK
        assert "access" in refresh_resp.data

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        me = api_client.get(reverse("auth-me"))
        assert me.status_code == status.HTTP_200_OK
        assert me.data["email"] == "user@example.com"

    def test_invalid_credentials(self, api_client):
        User.objects.create_user(
            email="user@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        response = api_client.post(
            reverse("auth-login"),
            {"email": "user@example.com", "password": "wrong-password"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "Invalid email or password" in str(response.data)

    def test_me_requires_auth(self, api_client):
        response = api_client.get(reverse("auth-me"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestLogout:
    def test_logout_blacklists_refresh(self, api_client):
        User.objects.create_user(
            email="user@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        login = api_client.post(
            reverse("auth-login"),
            {"email": "user@example.com", "password": "StrongPass123!"},
            format="json",
        )
        access = login.data["access"]
        refresh = login.data["refresh"]

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout = api_client.post(
            reverse("auth-logout"),
            {"refresh": refresh},
            format="json",
        )
        assert logout.status_code == status.HTTP_204_NO_CONTENT

        # Rotated refresh from login may differ; original refresh should be blacklisted
        reuse = api_client.post(
            reverse("auth-refresh"),
            {"refresh": refresh},
            format="json",
        )
        assert reuse.status_code == status.HTTP_401_UNAUTHORIZED

        # Logout remains safe to retry after the current refresh was revoked.
        assert api_client.post(
            reverse("auth-logout"), {"refresh": refresh}, format="json"
        ).status_code == status.HTTP_204_NO_CONTENT


@pytest.mark.django_db
class TestPasswordReset:
    def test_request_sends_email_for_known_user(self, api_client, settings):
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        User.objects.create_user(
            email="reset@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        response = api_client.post(
            reverse("auth-password-reset"),
            {"email": "reset@example.com"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert "password reset instructions" in response.data["detail"].lower()
        assert len(mail.outbox) == 1
        assert "password-reset/confirm" in mail.outbox[0].body

    def test_request_unknown_email_does_not_leak(self, api_client, settings):
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        response = api_client.post(
            reverse("auth-password-reset"),
            {"email": "nobody@example.com"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        assert "password reset instructions" in response.data["detail"].lower()
        assert len(mail.outbox) == 0

    def test_confirm_resets_password(self, api_client):
        user = User.objects.create_user(
            email="reset2@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        uid = make_password_reset_uid(user)
        token = default_token_generator.make_token(user)
        response = api_client.post(
            reverse("auth-password-reset-confirm"),
            {
                "uid": uid,
                "token": token,
                "password": "NewStrongPass456!",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.check_password("NewStrongPass456!")

        login = api_client.post(
            reverse("auth-login"),
            {"email": "reset2@example.com", "password": "NewStrongPass456!"},
            format="json",
        )
        assert login.status_code == status.HTTP_200_OK

    def test_reset_revokes_existing_access_and_refresh(self, api_client):
        user = User.objects.create_user(
            email="revoke@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        login = api_client.post(
            reverse("auth-login"),
            {"email": user.email, "password": "StrongPass123!"},
            format="json",
        )
        old_access = login.data["access"]
        old_refresh = login.data["refresh"]
        reset = api_client.post(
            reverse("auth-password-reset-confirm"),
            {
                "uid": make_password_reset_uid(user),
                "token": default_token_generator.make_token(user),
                "password": "NewStrongPass456!",
            },
            format="json",
        )
        assert reset.status_code == status.HTTP_200_OK

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {old_access}")
        assert api_client.get(reverse("auth-me")).status_code == status.HTTP_401_UNAUTHORIZED
        api_client.credentials()
        assert api_client.post(
            reverse("auth-refresh"), {"refresh": old_refresh}, format="json"
        ).status_code == status.HTTP_401_UNAUTHORIZED

    def test_confirm_rejects_bad_token(self, api_client):
        user = User.objects.create_user(
            email="reset3@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        uid = make_password_reset_uid(user)
        response = api_client.post(
            reverse("auth-password-reset-confirm"),
            {
                "uid": uid,
                "token": "not-a-valid-token",
                "password": "NewStrongPass456!",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestAuthRateLimits:
    def test_login_returns_429_after_threshold(self, api_client, settings):
        _set_throttle_rates(settings, login="2/min")
        User.objects.create_user(
            email="throttle@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        url = reverse("auth-login")
        payload = {"email": "throttle@example.com", "password": "wrong-password"}
        assert (
            api_client.post(url, payload, format="json").status_code
            == status.HTTP_400_BAD_REQUEST
        )
        assert (
            api_client.post(url, payload, format="json").status_code
            == status.HTTP_400_BAD_REQUEST
        )
        third = api_client.post(url, payload, format="json")
        assert third.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    def test_register_returns_429_after_threshold(self, api_client, settings):
        _set_throttle_rates(settings, register="2/min")
        url = reverse("auth-register")
        for i in range(2):
            resp = api_client.post(
                url,
                {
                    "email": f"reg{i}@example.com",
                    "password": "StrongPass123!",
                    "role": "seeker",
                },
                format="json",
            )
            assert resp.status_code == status.HTTP_201_CREATED
        third = api_client.post(
            url,
            {
                "email": "reg2@example.com",
                "password": "StrongPass123!",
                "role": "seeker",
            },
            format="json",
        )
        assert third.status_code == status.HTTP_429_TOO_MANY_REQUESTS
