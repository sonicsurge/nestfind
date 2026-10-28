import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief


@pytest.mark.django_db
def test_guardian_capability_is_not_stored_raw():
    client = User.objects.create_user(email="client-wave3@example.com", password="StrongPass123!", role=Role.SEEKER)
    brief = ScoutBrief.objects.create(client=client, budget_min_ksh=1, budget_max_ksh=2, preferred_areas="Nairobi")
    api = APIClient()
    api.force_authenticate(client)
    response = api.post(reverse("seeker-brief-share", kwargs={"brief_id": brief.id}), {}, format="json")
    assert response.status_code == 200
    brief.refresh_from_db()
    assert response.data["token"] not in brief.share_token_hash
    assert brief.share_token_prefix == response.data["token"][:16]

