import json

from django.core.management.base import BaseCommand

from apps.lifecycle.services import export_tombstone_ledger


class Command(BaseCommand):
    help = "Export the signed, redacted account-erasure tombstone ledger."

    def add_arguments(self, parser):
        parser.add_argument("--output", required=True)

    def handle(self, *args, **options):
        with open(options["output"], "w", encoding="utf-8") as handle:
            json.dump(export_tombstone_ledger(), handle, sort_keys=True)
        self.stdout.write(
            self.style.SUCCESS("Signed redacted tombstone ledger exported.")
        )
