"""Guardian capabilities use a keyed digest and a shared throttle (PR-9.34)."""

from unittest.mock import patch

import pytest

from apps.accounts.models import Role, User
from apps.scouts.models import ScoutBrief, ScoutStage
from apps.scouts.services import (
    capability_digest,
    create_or_rotate_share,
    get_active_brief_by_share_token,
)


@pytest.mark.django_db
def test_new_capability_does_not_use_password_hashing():
    client = User.objects.create_user(
        email="share-client@example.com", password="StrongPass123!", role=Role.SEEKER
    )
    brief = ScoutBrief.objects.create(
        client=client,
        budget_min_ksh=1000,
        budget_max_ksh=2000,
        preferred_areas="Kilimani",
        current_stage=ScoutStage.BRIEF,
    )
    create_or_rotate_share(brief)
    token = brief._issued_share_token
    assert brief.share_token_hash == capability_digest(token)
    with patch("apps.scouts.services.check_password", side_effect=AssertionError("hash")):
        found = get_active_brief_by_share_token(token)
    assert found is not None and found.pk == brief.pk
    with patch("apps.scouts.services.check_password", side_effect=AssertionError("hash")):
        assert get_active_brief_by_share_token(token[:16] + "wrong-suffix") is None
