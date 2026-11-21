from __future__ import annotations

from pathlib import PurePosixPath

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError

from apps.core.media import (
    MediaValidationError,
    detect_image_content_type,
    normalize_public_image,
)
from apps.lifecycle.services import queue_blob_deletion
from apps.listings.models import ListingPhoto, ListingStatus
from apps.verification.storage import private_media_storage

CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


class Command(BaseCommand):
    help = (
        "Inventory legacy ListingPhoto.image rows. Default is dry-run. "
        "--apply requires --reviewed-by and copies valid images into private "
        "quarantine/normalized fields; malformed sources are quarantined without "
        "normalization. --clear-legacy removes verified legacy references and "
        "queues public blob deletion."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Apply reviewed migration changes; default is dry-run inventory.",
        )
        parser.add_argument(
            "--reviewed-by",
            default="",
            help="Staff email that reviewed the inventory before --apply.",
        )
        parser.add_argument(
            "--clear-legacy",
            action="store_true",
            help=(
                "After verified private copies exist, clear ListingPhoto.image and "
                "queue the public blob for deletion. Requires --apply."
            ),
        )
        parser.add_argument(
            "--rollback",
            action="store_true",
            help="Clear copied private field references for rows retaining a legacy source.",
        )

    def _private_listing_media_names(self) -> set[str]:
        def walk(prefix: str) -> set[str]:
            try:
                directories, files = private_media_storage.listdir(prefix)
            except FileNotFoundError:
                return set()
            result = {f"{prefix}/{filename}" for filename in files}
            for directory in directories:
                result.update(walk(f"{prefix}/{directory}"))
            return result

        return walk("listing-media")

    def handle(self, *args, **options):
        apply = options["apply"]
        rollback = options["rollback"]
        clear_legacy = options["clear_legacy"]
        reviewed_by = (options["reviewed_by"] or "").strip()

        if rollback and not apply:
            raise CommandError("--rollback requires --apply.")
        if clear_legacy and not apply:
            raise CommandError("--clear-legacy requires --apply.")
        if rollback and clear_legacy:
            raise CommandError("Choose either --rollback or --clear-legacy, not both.")
        if apply and not reviewed_by:
            raise CommandError(
                "--apply requires --reviewed-by <staff-email> after inventory review."
            )
        reviewer = None
        if apply:
            User = get_user_model()
            try:
                reviewer = User.objects.get(email__iexact=reviewed_by)
            except User.DoesNotExist as exc:
                raise CommandError(
                    f"Unknown reviewer email for --reviewed-by: {reviewed_by}"
                ) from exc
            if not reviewer.is_staff:
                raise CommandError("--reviewed-by must identify a staff account.")

        photos = ListingPhoto.objects.select_related("listing").exclude(image="")
        total = photos.count()
        candidates = photos.filter(normalized_image="")
        all_photos = ListingPhoto.objects.all()
        referenced = {
            name
            for photo in all_photos.iterator()
            for name in (
                photo.quarantine_image.name,
                photo.normalized_image.name,
                photo.published_image.name,
            )
            if name
        }
        private_names = self._private_listing_media_names()
        orphan_count = len(private_names - referenced)
        self.stdout.write(
            f"legacy listing photos={total}; candidates needing private normalization={candidates.count()}"
        )
        self.stdout.write(
            f"private listing-media blobs={len(private_names)}; unreferenced={orphan_count} (not deleted)"
        )
        if apply:
            self.stdout.write(f"reviewed-by={reviewer.email}")

        migrated = invalid = rolled_back = cleared = quarantined = 0
        for photo in photos.iterator():
            if rollback:
                if photo.quarantine_image or photo.normalized_image or photo.published_image:
                    photo.quarantine_image = ""
                    photo.normalized_image = ""
                    photo.published_image = ""
                    photo.save(
                        update_fields=[
                            "quarantine_image",
                            "normalized_image",
                            "published_image",
                        ]
                    )
                    rolled_back += 1
                continue

            if clear_legacy:
                if not photo.normalized_image:
                    self.stdout.write(
                        self.style.WARNING(
                            f"skip clear; no verified normalized copy: {photo.id}"
                        )
                    )
                    continue
                legacy_key = photo.image.name
                photo.image = ""
                photo.save(update_fields=["image"])
                if legacy_key:
                    queue_blob_deletion(
                        storage_alias="public",
                        object_key=legacy_key,
                        owner=photo,
                        reason="legacy-listing-media-cleared",
                    )
                cleared += 1
                continue

            if photo.normalized_image:
                continue

            suffix = PurePosixPath(photo.image.name).suffix.lower()
            try:
                photo.image.open("rb")
                try:
                    source_bytes = photo.image.read()
                finally:
                    photo.image.close()
            except OSError as exc:
                invalid += 1
                self.stdout.write(
                    self.style.WARNING(f"unreadable legacy source {photo.id}: {exc}")
                )
                continue

            # Stored names are random and may not keep the original extension.
            content_type = CONTENT_TYPES.get(suffix) or detect_image_content_type(
                source_bytes
            )
            if content_type is None:
                invalid += 1
                if apply:
                    photo.quarantine_image.save(
                        "malformed.upload", ContentFile(source_bytes), save=False
                    )
                    photo.save(update_fields=["quarantine_image"])
                    quarantined += 1
                self.stdout.write(
                    self.style.WARNING(f"invalid extension quarantined={apply}: {photo.id}")
                )
                continue

            try:
                extension = {
                    "image/jpeg": ".jpg",
                    "image/png": ".png",
                    "image/webp": ".webp",
                }[content_type]
                source = SimpleUploadedFile(
                    f"legacy{extension}",
                    source_bytes,
                    content_type=content_type,
                )
                normalized = normalize_public_image(source)
            except (MediaValidationError, OSError) as exc:
                invalid += 1
                if apply:
                    photo.quarantine_image.save(
                        "malformed.upload", ContentFile(source_bytes), save=False
                    )
                    photo.save(update_fields=["quarantine_image"])
                    quarantined += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"malformed source quarantined={apply} {photo.id}: {exc}"
                    )
                )
                continue

            if not apply:
                migrated += 1
                continue

            photo.quarantine_image.save(
                "legacy.upload", ContentFile(source_bytes), save=False
            )
            photo.normalized_image.save("legacy.jpg", normalized, save=False)
            if photo.listing.status == ListingStatus.PUBLISHED:
                photo.normalized_image.open("rb")
                try:
                    derivative = ContentFile(photo.normalized_image.read())
                finally:
                    photo.normalized_image.close()
                photo.published_image.save("approved.jpg", derivative, save=False)
            photo.save(
                update_fields=[
                    "quarantine_image",
                    "normalized_image",
                    "published_image",
                ]
            )
            migrated += 1

        if rollback:
            mode = "applied-rollback"
            detail = f"rolled back={rolled_back}"
        elif clear_legacy:
            mode = "applied-clear-legacy"
            detail = f"cleared={cleared}"
        elif apply:
            mode = "applied"
            detail = f"normalized={migrated}; quarantined_malformed={quarantined}"
        else:
            mode = "dry-run"
            detail = f"valid candidates={migrated}"
        self.stdout.write(
            self.style.SUCCESS(
                f"{mode}: {detail}; invalid={invalid}; legacy sources "
                f"{'queued for deletion' if clear_legacy else 'retained until --clear-legacy'}"
            )
        )
