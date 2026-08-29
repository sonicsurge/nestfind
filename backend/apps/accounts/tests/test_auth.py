import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User


@pytest.fixture
def api_client():
    return APIClient()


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
