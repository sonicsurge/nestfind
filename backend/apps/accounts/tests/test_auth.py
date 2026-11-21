import base64
import json

import pytest
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.urls import reverse
from rest_framework import status
from rest_framework.settings import api_settings
from rest_framework.test import APIClient
from rest_framework.throttling import SimpleRateThrottle

from apps.accounts.models import REGISTER_ACCEPTED_DETAIL, Role, User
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


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _compact_jwt(header: dict, payload: dict) -> str:
    return (
        f"{_b64url(json.dumps(header, separators=(',', ':')).encode())}."
        f"{_b64url(json.dumps(payload, separators=(',', ':')).encode())}."
        f"{_b64url(b'sig')}"
    )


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
        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.data == {"detail": REGISTER_ACCEPTED_DETAIL}
        assert "access" not in response.data
        assert "refresh" not in response.data
        assert "user" not in response.data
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
        assert response.status_code == status.HTTP_202_ACCEPTED
        assert response.data == {"detail": REGISTER_ACCEPTED_DETAIL}
        assert User.objects.get(email="student@example.com").role == Role.STUDENT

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
        assert response.status_code == status.HTTP_202_ACCEPTED
        user = User.objects.get(email="poster@example.com")
        assert user.role == Role.POSTER
        assert user.poster_type == "landlord"

    def test_duplicate_email_indistinguishable(self, api_client):
        first = api_client.post(
            reverse("auth-register"),
            {
                "email": "dup@example.com",
                "password": "StrongPass123!",
                "role": "seeker",
            },
            format="json",
        )
        second = api_client.post(
            reverse("auth-register"),
            {
                "email": "dup@example.com",
                "password": "AnotherStrong456!",
                "role": "poster",
                "poster_type": "agent",
            },
            format="json",
        )
        assert first.status_code == status.HTTP_202_ACCEPTED
        assert second.status_code == status.HTTP_202_ACCEPTED
        assert first.data == second.data == {"detail": REGISTER_ACCEPTED_DETAIL}
        assert User.objects.filter(email="dup@example.com").count() == 1
        existing = User.objects.get(email="dup@example.com")
        assert existing.role == Role.SEEKER
        assert existing.check_password("StrongPass123!")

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

    def test_reject_email_similar_password(self, api_client):
        email = "alice.hunter@example.com"
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": email,
                # Exact email attribute must fail UserAttributeSimilarityValidator.
                "password": email,
                "role": "seeker",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.filter(email=email).exists()

    def test_reject_name_like_local_part_password(self, api_client):
        # User has no first_name; the email local-part is the closest name attribute
        # Django's similarity validator splits on non-word characters.
        email = "micaiahnamepart@example.com"
        response = api_client.post(
            reverse("auth-register"),
            {
                "email": email,
                "password": "micaiahnamepart",
                "role": "seeker",
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not User.objects.filter(email=email).exists()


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
    def test_logout_blacklists_refresh_and_bumps_auth_version(self, api_client):
        user = User.objects.create_user(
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
        prior_version = user.auth_version

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        logout = api_client.post(
            reverse("auth-logout"),
            {"refresh": refresh},
            format="json",
        )
        assert logout.status_code == status.HTTP_204_NO_CONTENT
        user.refresh_from_db()
        assert user.auth_version == prior_version + 1

        reuse = api_client.post(
            reverse("auth-refresh"),
            {"refresh": refresh},
            format="json",
        )
        assert reuse.status_code == status.HTTP_401_UNAUTHORIZED

        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        assert api_client.get(reverse("auth-me")).status_code == status.HTTP_401_UNAUTHORIZED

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

    def test_confirm_rejects_email_similar_password(self, api_client):
        email = "name.similar@example.com"
        user = User.objects.create_user(
            email=email,
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        response = api_client.post(
            reverse("auth-password-reset-confirm"),
            {
                "uid": make_password_reset_uid(user),
                "token": default_token_generator.make_token(user),
                "password": email,
            },
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert user.check_password("StrongPass123!")


@pytest.mark.django_db
class TestMalformedJwt:
    def test_refresh_malformed_token_is_4xx(self, api_client):
        response = api_client.post(
            reverse("auth-refresh"),
            {"refresh": "not-a-jwt"},
            format="json",
        )
        assert response.status_code in {
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_401_UNAUTHORIZED,
        }
        assert response.status_code < 500

    def test_refresh_deeply_nested_header_is_4xx(self, api_client):
        nested = {"a": 1}
        for _ in range(12):
            nested = {"n": nested}
        token = _compact_jwt({"alg": "HS256", "typ": "JWT", "x": nested}, {"sub": "1"})
        response = api_client.post(
            reverse("auth-refresh"),
            {"refresh": token},
            format="json",
        )
        assert response.status_code in {
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_401_UNAUTHORIZED,
        }
        assert response.status_code < 500

    def test_refresh_oversized_token_is_4xx(self, api_client):
        huge = "a" * 20_000
        token = _compact_jwt({"alg": "HS256", "typ": "JWT"}, {"pad": huge})
        response = api_client.post(
            reverse("auth-refresh"),
            {"refresh": token},
            format="json",
        )
        assert response.status_code in {
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_401_UNAUTHORIZED,
        }
        assert response.status_code < 500

    def test_me_rejects_malformed_bearer(self, api_client):
        api_client.credentials(HTTP_AUTHORIZATION="Bearer not.a.jwt")
        response = api_client.get(reverse("auth-me"))
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestPrivilegeInvariants:
    def test_manager_rejects_staff_without_admin_role(self):
        with pytest.raises(ValidationError):
            User.objects.create_user(
                email="staff-seeker@example.com",
                password="StrongPass123!",
                role=Role.SEEKER,
                is_staff=True,
            )

    def test_manager_rejects_admin_without_staff(self):
        with pytest.raises(ValidationError):
            User.objects.create_user(
                email="role-admin@example.com",
                password="StrongPass123!",
                role=Role.ADMIN,
                is_staff=False,
            )

    def test_superuser_requires_admin_and_staff(self):
        user = User.objects.create_superuser(
            email="root@example.com",
            password="StrongPass123!",
        )
        assert user.role == Role.ADMIN
        assert user.is_staff is True
        assert user.is_superuser is True

    def test_database_rejects_inconsistent_row(self):
        user = User.objects.create_user(
            email="ok@example.com",
            password="StrongPass123!",
            role=Role.SEEKER,
        )
        with pytest.raises((IntegrityError, ValidationError)):
            with transaction.atomic():
                User.objects.filter(pk=user.pk).update(is_staff=True)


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
            assert resp.status_code == status.HTTP_202_ACCEPTED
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
