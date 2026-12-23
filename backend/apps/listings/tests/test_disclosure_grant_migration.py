"""PR-9.75: migration 0013 splits each grant into a seeker row and a scout row."""

from datetime import timedelta

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

BEFORE = [("listings", "0012_property_type_moderation")]
AFTER = [("listings", "0013_disclosure_grant_party_split")]


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.loader.build_graph()
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def migrated_back():
    """Run each test from 0012 and restore the latest schema afterwards."""
    yield _migrate(BEFORE)
    _migrate(
        [(app, name) for app, name in MigrationExecutor(connection).loader.graph.leaf_nodes()]
    )


@pytest.mark.django_db(transaction=True)
def test_forward_split_and_backward_merge(migrated_back):
    old = migrated_back
    # Users live in an app this migration does not touch; the table already has
    # its latest shape, so create them through the real model.
    from apps.accounts.models import User

    Listing = old.get_model("listings", "Listing")
    PropertyType = old.get_model("listings", "PropertyType")
    Grant = old.get_model("listings", "ListingDisclosureGrant")
    Event = old.get_model("listings", "ListingDisclosureAccessEvent")

    def user(email, role):
        return User.objects.create_user(email=email, password="x", role=role)

    poster = user("mig.poster@example.invalid", "poster")
    seeker = user("mig.seeker@example.invalid", "seeker")
    scout = user("mig.scout@example.invalid", "scout")
    staff = User.objects.create_superuser(email="mig.staff@example.invalid", password="x")
    ptype = PropertyType.objects.create(name="Mig type", slug="mig-type")
    listing = Listing.objects.create(
        poster_id=poster.pk, title="Mig", description="d", property_type=ptype,
        rent_ksh=10000, location_text="x", status="published",
    )
    now = timezone.now()

    def grant(**extra):
        row = Grant.objects.create(
            listing=listing, seeker_id=seeker.pk, assigned_scout_id=scout.pk,
            issued_by_id=staff.pk, scheduled_for=now, expires_at=extra.pop("expires_at", now + timedelta(days=7)),
            **extra,
        )
        return row

    active = grant()
    revoked = grant(
        revoked_at=now, revoked_by_id=staff.pk, revocation_reason="Staff revoked it."
    )
    expired = grant(expires_at=now - timedelta(days=1))
    by_seeker = Event.objects.create(
        listing=listing, actor_id=seeker.pk, grant=active, decision="served"
    )
    by_scout = Event.objects.create(
        listing=listing, actor_id=scout.pk, grant=active, decision="served"
    )
    originals = {
        row.pk: (row.issued_at, row.expires_at, row.revoked_at, row.revoked_by_id,
                 row.revocation_reason)
        for row in (active, revoked, expired)
    }

    new = _migrate(AFTER)
    NewGrant = new.get_model("listings", "ListingDisclosureGrant")
    NewEvent = new.get_model("listings", "ListingDisclosureAccessEvent")
    assert NewGrant.objects.count() == 6
    for pk, state in originals.items():
        seeker_row = NewGrant.objects.get(pk=pk)
        assert seeker_row.party == "seeker"
        scout_row = NewGrant.objects.get(pair_id=seeker_row.pair_id, party="scout")
        assert scout_row.pk != pk
        for row in (seeker_row, scout_row):
            assert (
                row.issued_at, row.expires_at, row.revoked_at, row.revoked_by_id,
                row.revocation_reason,
            ) == state
            assert row.seeker_id == seeker.pk
            assert row.assigned_scout_id == scout.pk
    seeker_event = NewEvent.objects.get(pk=by_seeker.pk)
    scout_event = NewEvent.objects.get(pk=by_scout.pk)
    assert seeker_event.grant_id == active.pk
    scout_row = NewGrant.objects.get(party="scout", pair_id=NewGrant.objects.get(pk=active.pk).pair_id)
    assert scout_event.grant_id == scout_row.pk

    old_again = _migrate(BEFORE)
    Grant = old_again.get_model("listings", "ListingDisclosureGrant")
    Event = old_again.get_model("listings", "ListingDisclosureAccessEvent")
    assert Grant.objects.count() == 3
    assert set(Grant.objects.values_list("pk", flat=True)) == set(originals)
    assert Event.objects.get(pk=by_scout.pk).grant_id == active.pk
    assert Event.objects.get(pk=by_seeker.pk).grant_id == active.pk
