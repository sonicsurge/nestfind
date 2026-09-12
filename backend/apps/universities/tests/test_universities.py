import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.universities.models import University


@pytest.fixture
def api_client():
    return APIClient()


@pytest.mark.django_db
def test_universities_empty(api_client):
    response = api_client.get(reverse("universities-list"))
    assert response.status_code == status.HTTP_200_OK
    assert response.data == []


@pytest.mark.django_db
def test_admin_patch_university(api_client):
    uni = University.objects.create(name="KU", slug="ku", is_active=True)
    staff = User.objects.create_superuser(
        email="admin2@example.com",
        password="StrongPass123!",
    )
    login = api_client.post(
        reverse("auth-login"),
        {"email": staff.email, "password": "StrongPass123!"},
        format="json",
    )
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
    response = api_client.patch(
        reverse("admin-universities-detail", kwargs={"university_id": uni.id}),
        {"name": "Kenyatta University"},
        format="json",
    )
    assert response.status_code == status.HTTP_200_OK
    assert response.data["name"] == "Kenyatta University"
