"""Dry-run inventory: count listing-photo originals that still contain EXIF or XMP.

PR-9.63 / NF-SEC-066: listing originals uploaded before this PR were stored raw
and may still contain EXIF, GPS or XMP metadata.  This read-only command counts
them so PR-10 can decide on a backfill.  It never writes to the database or
modifies any stored blob.

Usage::

    python manage.py audit_listing_photo_metadata

Options::

    --limit N   Stop after inspecting N photo originals (default: unlimited).
    --verbose   Print one line per photo with markers found.
"""

from django.core.management.base import BaseCommand

from apps.listings.models import ListingPhoto

# Byte markers that indicate a raw (un-stripped) JPEG original.
_EXIF_MARKER = b"Exif\x00\x00"
_XMP_MARKER = b"http://ns.adobe.com/xap/1.0/"
_XMP_ALT = b"adobe:ns:meta/"
_COM_MARKER = b"\xff\xfe"


def _has_metadata(data: bytes) -> dict[str, bool]:
    return {
        "exif": _EXIF_MARKER in data,
        "xmp": _XMP_MARKER in data or _XMP_ALT in data,
        "com": _COM_MARKER in data,
    }


class Command(BaseCommand):
    help = (
        "Dry-run: count ListingPhoto quarantine_image blobs that still contain "
        "EXIF, GPS or XMP metadata.  Reads only; never modifies any data. "
        "(PR-9.63 / NF-SEC-066)"
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--limit",
            type=int,
            default=None,
            metavar="N",
            help="Stop after inspecting N originals (default: all).",
        )
        parser.add_argument(
            "--verbose",
            action="store_true",
            help="Print one line per photo listing any markers found.",
        )

    def handle(self, *args, **options):
        limit = options["limit"]
        verbose = options["verbose"]

        qs = ListingPhoto.objects.exclude(quarantine_image="").order_by("pk")
        if limit is not None:
            qs = qs[: limit]

        total = 0
        with_exif = 0
        with_xmp = 0
        with_com = 0
        flagged = 0
        unreadable = 0

        for photo in qs:
            total += 1
            try:
                with photo.quarantine_image.open("rb") as fh:
                    data = fh.read(65_536)  # read up to 64 KiB (markers are near the start)
            except (OSError, ValueError, Exception):
                unreadable += 1
                if verbose:
                    self.stdout.write(f"  photo {photo.pk}: UNREADABLE")
                continue

            markers = _has_metadata(data)
            if markers["exif"]:
                with_exif += 1
            if markers["xmp"]:
                with_xmp += 1
            if markers["com"]:
                with_com += 1
            if any(markers.values()):
                flagged += 1

            if verbose:
                found = [k for k, v in markers.items() if v]
                if found:
                    self.stdout.write(f"  photo {photo.pk}: {', '.join(found)}")

        self.stdout.write("--- audit_listing_photo_metadata (dry-run) ---")
        self.stdout.write(f"photos inspected : {total}")
        self.stdout.write(f"with exif        : {with_exif}")
        self.stdout.write(f"with xmp         : {with_xmp}")
        self.stdout.write(f"with com         : {with_com}")
        self.stdout.write(f"unreadable       : {unreadable}")
        self.stdout.write(f"flagged (any)    : {flagged}")
        self.stdout.write("No data was modified.")
