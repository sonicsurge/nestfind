from __future__ import annotations

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.lifecycle.models import BlobDeletionTask, MediaOrphanInventory
from apps.lifecycle.services import (
    ALLOWED_STORAGE,
    queue_blob_deletion,
    storage_for_alias,
)
from apps.listings.models import ListingPhoto
from apps.scouts.models import ChatMessage
from apps.verification.models import VerificationApplication


def _walk(storage, prefix: str) -> list[str]:
    try:
        directories, files = storage.listdir(prefix.rstrip("/"))
    except FileNotFoundError:
        return []
    names = [f"{prefix.rstrip('/')}/{name}" for name in files]
    for directory in directories:
        names.extend(_walk(storage, f"{prefix.rstrip('/')}/{directory}"))
    return names


def _references() -> set[tuple[str, str]]:
    refs: set[tuple[str, str]] = set()
    for photo in ListingPhoto.objects.iterator():
        for field, alias in (
            ("image", "public"),
            ("quarantine_image", "private"),
            ("normalized_image", "private"),
            ("published_image", "private"),
        ):
            value = getattr(photo, field).name
            if value:
                refs.add((alias, value))
    for message in ChatMessage.objects.exclude(attachment="").iterator():
        refs.add(("private", message.attachment.name))
    for application in VerificationApplication.objects.iterator():
        for field in ("id_front", "id_back", "selfie", "approval_letter"):
            value = getattr(application, field).name
            if value:
                refs.add(("private", value))
    return refs


class Command(BaseCommand):
    help = "Inventory allowlisted media orphans; apply only a reviewed dry-run with explicit confirmation."

    def add_arguments(self, parser):
        parser.add_argument("--limit", type=int, default=100)
        parser.add_argument("--minimum-age-hours", type=int, default=24)
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--inventory-id")
        parser.add_argument("--confirm-delete-orphans", action="store_true")

    def handle(self, *args, **options):
        limit = max(1, min(options["limit"], 1000))
        if options["apply"]:
            if not (options["inventory_id"] and options["confirm_delete_orphans"]):
                raise CommandError(
                    "--apply requires --inventory-id and --confirm-delete-orphans."
                )
            try:
                inventory = MediaOrphanInventory.objects.get(pk=options["inventory_id"])
            except (MediaOrphanInventory.DoesNotExist, ValueError) as exc:
                raise CommandError("Reviewed dry-run inventory was not found.") from exc
            if inventory.applied_at:
                self.stdout.write("already applied; queued=0")
                return
            queued = 0
            # A file can come back into use between the dry run and this step.
            referenced = _references()
            for item in inventory.candidates[:limit]:
                if (item["storage_alias"], item["object_key"]) in referenced:
                    continue
                task = queue_blob_deletion(
                    storage_alias=item["storage_alias"],
                    object_key=item["object_key"],
                    reason="orphan_reconciliation",
                )
                if task:
                    queued += 1
            inventory.reviewed_at = timezone.now()
            inventory.applied_at = timezone.now()
            inventory.save(update_fields=["reviewed_at", "applied_at"])
            self.stdout.write(
                self.style.SUCCESS(f"applied inventory={inventory.id}; queued={queued}")
            )
            return

        minimum_age = max(1, options["minimum_age_hours"]) * 3600
        cutoff = timezone.now() - timedelta(seconds=minimum_age)
        referenced = _references()
        pending = set(
            BlobDeletionTask.objects.values_list("storage_alias", "object_key")
        )
        candidates = []
        for alias, prefixes in ALLOWED_STORAGE.items():
            storage = storage_for_alias(alias)
            for prefix in prefixes:
                for key in sorted(_walk(storage, prefix)):
                    if len(candidates) >= limit:
                        break
                    if (alias, key) in referenced or (alias, key) in pending:
                        continue
                    try:
                        modified = (
                            timezone.make_aware(storage.get_modified_time(key))
                            if timezone.is_naive(storage.get_modified_time(key))
                            else storage.get_modified_time(key)
                        )
                    except (NotImplementedError, OSError, FileNotFoundError):
                        continue
                    if modified > cutoff:
                        continue
                    candidates.append({"storage_alias": alias, "object_key": key})
        inventory = MediaOrphanInventory.objects.create(
            minimum_age_seconds=minimum_age,
            candidates=candidates,
            candidate_count=len(candidates),
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"dry-run inventory={inventory.id}; candidates={len(candidates)}; bounded_limit={limit}"
            )
        )
