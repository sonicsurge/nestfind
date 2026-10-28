import hashlib
import json

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User
from apps.lifecycle.models import RestoreGate
from apps.lifecycle.services import subject_digest, verify_tombstone_ledger


class Command(BaseCommand):
    help = "Validate/replay an erasure ledger before enabling media after a restore."

    def add_arguments(self, parser):
        parser.add_argument("--ledger", required=True)
        parser.add_argument("--restore-run-id", required=True)
        parser.add_argument("--confirm-restore-reconciliation", action="store_true")

    def handle(self, *args, **options):
        if not options["confirm_restore_reconciliation"]:
            raise CommandError(
                "Refusing restore reconciliation without --confirm-restore-reconciliation."
            )
        with open(options["ledger"], encoding="utf-8") as handle:
            payload = json.load(handle)
        if not verify_tombstone_ledger(payload):
            raise CommandError("Tombstone ledger signature is invalid.")
        digests = {item.get("subject_digest") for item in payload.get("tombstones", [])}
        if not digests or not all(
            isinstance(value, str) and len(value) == 64 for value in digests
        ):
            raise CommandError("Ledger has no valid tombstone records.")
        # Restored User primary keys retain their historical UUIDs, allowing keyed matching
        # without putting those identifiers in the ledger itself.
        from apps.lifecycle.services import erase_account

        applied = 0
        with transaction.atomic():
            for user in User.objects.select_for_update().filter(is_active=True):
                if subject_digest(user.pk) in digests:
                    erase_account(user)
                    applied += 1
            digest = hashlib.sha256(
                json.dumps(payload, sort_keys=True).encode("utf-8")
            ).hexdigest()
            RestoreGate.objects.update_or_create(
                restore_run_id=options["restore_run_id"],
                defaults={"ledger_digest": digest},
            )
        self.stdout.write(
            self.style.SUCCESS(
                f"restore reconciliation completed; erasures_reapplied={applied}"
            )
        )
