from django.core.management.base import BaseCommand

from apps.core.reconciliation import reconcile_byte_reservations


class Command(BaseCommand):
    help = (
        "Release byte reservations older than the TTL. "
        "Deletes a recorded blob only when no model still references it."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Count expired holds and unreferenced blobs without deleting them.",
        )

    def handle(self, *args, **options):
        result = reconcile_byte_reservations(apply=not options["dry_run"])
        self.stdout.write(
            "released={released} deleted_blobs={deleted_blobs} kept_blobs={kept_blobs} apply={apply}".format(
                **result
            )
        )
