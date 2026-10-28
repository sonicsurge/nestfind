from __future__ import annotations

from pathlib import PurePosixPath

from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError

from apps.core.media import MediaValidationError, normalize_public_image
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
        "Inventory legacy listing photos and, only with --apply, copy valid legacy "
        "files to private quarantine/normalized fields. Source blobs are retained."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Copy valid legacy images into private fields; default is dry-run.",
        )
        parser.add_argument(
            "--rollback",
            action="store_true",
            help="Clear copied field references for rows retaining a legacy source.",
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
        if rollback and not apply:
            raise CommandError("--rollback requires --apply.")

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

        migrated = invalid = rolled_back = 0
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
            if photo.normalized_image:
                continue
            suffix = PurePosixPath(photo.image.name).suffix.lower()
            content_type = CONTENT_TYPES.get(suffix)
            if content_type is None:
                invalid += 1
                self.stdout.write(self.style.WARNING(f"invalid extension: {photo.id}"))
                continue
            try:
                photo.image.open("rb")
                try:
                    source_bytes = photo.image.read()
                finally:
                    photo.image.close()
                source = SimpleUploadedFile(
                    PurePosixPath(photo.image.name).name,
                    source_bytes,
                    content_type=content_type,
                )
                normalized = normalize_public_image(source)
            except (MediaValidationError, OSError) as exc:
                invalid += 1
                self.stdout.write(self.style.WARNING(f"invalid/unreadable {photo.id}: {exc}"))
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

        mode = "applied" if apply else "dry-run"
        self.stdout.write(
            self.style.SUCCESS(
                f"{mode}: {'rolled back' if rollback else 'valid candidates'}={rolled_back if rollback else migrated}; invalid={invalid}; legacy sources retained"
            )
        )
