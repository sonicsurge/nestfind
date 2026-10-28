import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutStage


@pytest.fixture
def api_client():
    return APIClient()


def _auth_as(api_client, user: User) -> None:
    login = api_client.post(
        reverse("auth-login"),
        {"email": user.email, "password": "StrongPass123!"},
        format="json",
    )
    assert login.status_code == status.HTTP_200_OK
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")


@pytest.fixture
def seeker(db):
    return User.objects.create_user(
        email="seeker@example.com",
        password="StrongPass123!",
        role=Role.SEEKER,
    )


@pytest.fixture
def student(db):
    return User.objects.create_user(
        email="student@example.com",
        password="StrongPass123!",
        role=Role.STUDENT,
    )


@pytest.fixture
def scout(db):
    return User.objects.create_user(
        email="scout@example.com",
        password="StrongPass123!",
        role=Role.SCOUT,
    )


@pytest.fixture
def staff(db):
    return User.objects.create_superuser(
        email="admin@example.com",
        password="StrongPass123!",
    )


def _brief_payload(**overrides):
    data = {
        "budget_min_ksh": 15000,
        "budget_max_ksh": 25000,
        "preferred_areas": "Kilimani, South B",
        "must_haves": {"wifi": True, "furnished": True},
        "move_in_date": "2026-10-01",
    }
    data.update(overrides)
    return data


@pytest.mark.django_db
class TestSeekerBriefs:
    def test_seeker_creates_and_lists_brief(self, api_client, seeker):
        _auth_as(api_client, seeker)
        create = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        assert create.status_code == status.HTTP_201_CREATED
        assert create.data["current_stage"] == ScoutStage.BRIEF
        assert create.data["payment_allowed"] is False
        brief_id = create.data["id"]

        detail = api_client.get(
            reverse("seeker-brief-detail", kwargs={"brief_id": brief_id})
        )
        assert detail.status_code == status.HTTP_200_OK
        assert detail.data["preferred_areas"] == "Kilimani, South B"
        assert len(detail.data["stage_logs"]) >= 1

        listing = api_client.get(reverse("seeker-brief-list-create"))
        assert listing.status_code == status.HTTP_200_OK
        assert len(listing.data) == 1

    def test_poster_cannot_create_brief(self, api_client, db):
        poster = User.objects.create_user(
            email="poster@example.com",
            password="StrongPass123!",
            role=Role.POSTER,
            poster_type="landlord",
        )
        _auth_as(api_client, poster)
        response = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        assert response.status_code == status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestAssignAndPipeline:
    def test_full_path_brief_to_completed(self, api_client, seeker, scout, staff):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        brief_id = created.data["id"]

        _auth_as(api_client, staff)
        assign = api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )
        assert assign.status_code == status.HTTP_200_OK
        assert assign.data["current_stage"] == ScoutStage.SCOUTING
        assert assign.data["assigned_scout"] == scout.id

        _auth_as(api_client, scout)
        note = api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.SCOUTING, "notes": "Vetted 3 bedsitters near UoN."},
            format="json",
        )
        assert note.status_code == status.HTTP_200_OK

        stages = [
            ScoutStage.VIEWINGS,
            ScoutStage.NEGOTIATION,
            ScoutStage.DOCUMENTATION,
            ScoutStage.COMPLETED,
        ]
        for stage in stages:
            response = api_client.patch(
                reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
                {"stage": stage, "notes": f"Advanced to {stage}."},
                format="json",
            )
            assert response.status_code == status.HTTP_200_OK, response.data
            assert response.data["current_stage"] == stage

        _auth_as(api_client, staff)
        lease = api_client.patch(
            reverse("admin-brief-patch", kwargs={"brief_id": brief_id}),
            {
                "lease_confirmed": True,
                "reason": "Lease documents were reviewed by the administrator.",
            },
            format="json",
        )
        assert lease.status_code == status.HTTP_200_OK
        assert lease.data["lease_confirmed"] is True

        _auth_as(api_client, seeker)
        tracker = api_client.get(
            reverse("seeker-brief-detail", kwargs={"brief_id": brief_id})
        )
        assert tracker.data["current_stage"] == ScoutStage.COMPLETED
        assert "lease_confirmed" not in tracker.data

    def test_reject_early_service_fee_paid(self, api_client, seeker, scout, staff):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        brief_id = created.data["id"]

        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )

        # Financial changes require a reason and cannot be made by a scout.
        early = api_client.patch(
            reverse("admin-brief-patch", kwargs={"brief_id": brief_id}),
            {"service_fee_paid": True},
            format="json",
        )
        assert early.status_code == status.HTTP_400_BAD_REQUEST
        assert "reason" in early.data

        _auth_as(api_client, scout)
        early_scout = api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {
                "stage": ScoutStage.SCOUTING,
                "notes": "Still scouting",
                "service_fee_paid": True,
            },
            format="json",
        )
        assert early_scout.status_code == status.HTTP_400_BAD_REQUEST

        api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.SCOUTING, "notes": "Found candidates."},
            format="json",
        )
        to_viewings = api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.VIEWINGS, "notes": "Viewing booked."},
            format="json",
        )
        assert to_viewings.status_code == status.HTTP_200_OK
        assert to_viewings.data["payment_allowed"] is True

        viewing = api_client.post(
            reverse("scout-viewing-create", kwargs={"brief_id": brief_id}),
            {"completed": True, "evidence_note": "Accompanied viewing completed."},
            format="json",
        )
        assert viewing.status_code == status.HTTP_201_CREATED

        _auth_as(api_client, seeker)
        confirmed = api_client.post(
            reverse(
                "seeker-viewing-confirm",
                kwargs={"brief_id": brief_id, "viewing_id": viewing.data["id"]},
            ),
            format="json",
        )
        assert confirmed.status_code == status.HTTP_200_OK

        _auth_as(api_client, staff)
        paid = api_client.patch(
            reverse("admin-brief-patch", kwargs={"brief_id": brief_id}),
            {
                "service_fee_paid": True,
                "service_fee_quoted_ksh": 3000,
                "reason": "Client confirmed the completed accompanied viewing.",
            },
            format="json",
        )
        assert paid.status_code == status.HTTP_200_OK
        assert paid.data["service_fee_paid"] is True

    def test_manual_commission_fields_without_mpesa(
        self, api_client, seeker, scout, staff
    ):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        brief_id = created.data["id"]
        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )
        patched = api_client.patch(
            reverse("admin-brief-patch", kwargs={"brief_id": brief_id}),
            {
                "lease_confirmed": True,
                "commission_amount_ksh": 5000,
                "commission_paid": True,
                "reason": "Lease documentation and commission receipt were reviewed.",
            },
            format="json",
        )
        assert patched.status_code == status.HTTP_200_OK
        assert patched.data["lease_confirmed"] is True
        assert patched.data["commission_amount_ksh"] == 5000
        assert patched.data["commission_paid"] is True

    def test_cannot_skip_to_viewings_without_note(
        self, api_client, seeker, scout, staff
    ):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        brief_id = created.data["id"]
        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )
        _auth_as(api_client, scout)
        response = api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.VIEWINGS, "notes": ""},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "scouting note" in response.data["detail"].lower()

    def test_cannot_skip_stages(self, api_client, seeker, scout, staff):
        _auth_as(api_client, seeker)
        created = api_client.post(
            reverse("seeker-brief-list-create"),
            _brief_payload(),
            format="json",
        )
        brief_id = created.data["id"]
        _auth_as(api_client, staff)
        api_client.post(
            reverse("admin-brief-assign-scout", kwargs={"brief_id": brief_id}),
            {"scout_id": str(scout.id)},
            format="json",
        )
        _auth_as(api_client, scout)
        response = api_client.patch(
            reverse("scout-brief-stage", kwargs={"brief_id": brief_id}),
            {"stage": ScoutStage.NEGOTIATION, "notes": "skip"},
            format="json",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
