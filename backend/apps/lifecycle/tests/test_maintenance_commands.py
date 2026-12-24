"""Maintenance commands that staff run by hand, one of which deletes files."""

import json
import os
import re
from datetime import timedelta

import pytest
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.lifecycle.models import (
    BlobDeletionTask,
    MediaOrphanInventory,
)
from apps.lifecycle.services import erase_account, verify_tombstone_ledger
from apps.listings.models import Listing, ListingPhoto, PropertyType
from apps.verification.storage import private_media_storage as storage

pytestmark = pytest.mark.django_db


@pytest.fixture
def listing():
    poster = User.objects.create_user(
        email="maintenance@example.com",
        password="StrongPass123!",
        role=Role.POSTER,
        poster_type="landlord",
    )
    return Listing.objects.create(
        poster=poster,
        property_type=PropertyType.objects.create(name="Test flat", is_system=True),
        title="Flat",
        rent_ksh=10000,
        location_text="Kilimani",
    )


@pytest.fixture
def store():
    """Save a private file with a chosen age, and tidy up afterwards."""
    saved = []

    def save(name, *, hours_old, content=b"data"):
        key = storage.save(f"listing-media/maintenance/{name}", ContentFile(content))
        saved.append(key)
        then = (timezone.now() - timedelta(hours=hours_old)).timestamp()
        os.utime(storage.path(key), (then, then))
        return key

    yield save
    for key in saved:
        storage.delete(key)


def dry_run(**options) -> MediaOrphanInventory:
    call_command("reconcile_media_orphans", **options)
    return MediaOrphanInventory.objects.latest("created_at")


def apply(inventory):
    call_command(
        "reconcile_media_orphans",
        apply=True,
        inventory_id=str(inventory.id),
        confirm_delete_orphans=True,
    )


def queued() -> set[str]:
    return set(BlobDeletionTask.objects.values_list("object_key", flat=True))


def test_dry_run_lists_only_old_unused_files_and_deletes_nothing(listing, store):
    orphan = store("orphan.jpg", hours_old=48)
    recent = store("recent.jpg", hours_old=1)
    in_use = store("in-use.jpg", hours_old=48)
    ListingPhoto.objects.create(listing=listing, normalized_image=in_use)

    found = {item["object_key"] for item in dry_run().candidates}

    assert orphan in found
    assert not {recent, in_use} & found
    assert queued() == set()
    assert storage.exists(orphan)


def test_apply_queues_the_reviewed_files_once(store):
    orphan = store("orphan.jpg", hours_old=48)
    inventory = dry_run()

    apply(inventory)
    assert orphan in queued()

    BlobDeletionTask.objects.all().delete()
    apply(inventory)
    assert queued() == set()


def test_apply_keeps_a_file_that_came_back_into_use(listing, store):
    orphan = store("orphan.jpg", hours_old=48)
    restored = store("restored.jpg", hours_old=48)
    inventory = dry_run()
    ListingPhoto.objects.create(listing=listing, normalized_image=restored)

    apply(inventory)

    assert orphan in queued()
    assert restored not in queued()


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"confirm_delete_orphans": True},
        {"inventory_id": "7f6a0f0e-5b8e-4a53-9f0c-0d6d3c1f2a11"},
        {
            "inventory_id": "7f6a0f0e-5b8e-4a53-9f0c-0d6d3c1f2a11",
            "confirm_delete_orphans": True,
        },
    ],
)
def test_apply_needs_a_reviewed_inventory_and_a_confirmation(options):
    with pytest.raises(CommandError):
        call_command("reconcile_media_orphans", apply=True, **options)


def test_exported_ledger_is_signed_and_holds_no_personal_data(tmp_path):
    user = User.objects.create_user(
        email="leaving@example.com", password="StrongPass123!", role=Role.SEEKER
    )
    erase_account(user)
    output = tmp_path / "ledger.json"

    call_command("export_tombstone_ledger", output=str(output))

    assert "leaving@example.com" not in output.read_text()
    ledger = json.loads(output.read_text())
    assert verify_tombstone_ledger(ledger)
    assert set(ledger["tombstones"][0]) == {
        "subject_digest", "completed_at", "schema_version",
    }
    ledger["tombstones"][0]["subject_digest"] = "b" * 64
    assert not verify_tombstone_ledger(ledger)


def test_photo_audit_counts_each_flagged_photo_once(listing, store, capsys):
    for number, content in enumerate(
        (b"clean", b"Exif\x00\x00", b"adobe:ns:meta/", b"Exif\x00\x00 adobe:ns:meta/")
    ):
        key = store(f"photo-{number}.jpg", hours_old=1, content=content)
        ListingPhoto.objects.create(listing=listing, sort_order=number, quarantine_image=key)
    gone = ListingPhoto.objects.create(
        listing=listing, sort_order=9, quarantine_image="listing-media/missing.jpg"
    )

    call_command("audit_listing_photo_metadata", verbose=True)

    out = capsys.readouterr().out
    counts = dict(re.findall(r"^(\w[\w ()]+?)\s*: (\d+)$", out, re.M))
    assert counts == {
        "photos inspected": "5", "with exif": "2", "with xmp": "2", "with com": "0",
        "unreadable": "1", "flagged (any)": "3",
    }
    assert f"photo {gone.pk}: UNREADABLE" in out
