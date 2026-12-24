from django.core.management.base import BaseCommand

from apps.listings.models import Listing, ListingStatus, PropertyType
from apps.listings.property_type_backfill import build_plan


class Command(BaseCommand):
    help = (
        "Print the PR-9.41 property-type backfill plan without changing data. "
        "Reads only legacy columns, so it can run before `migrate`."
    )

    def handle(self, *args, **options):
        rows = list(
            PropertyType.objects.order_by().values_list(
                "id", "name", "is_system", "created_at"
            )
        )
        published = Listing.objects.filter(
            status=ListingStatus.PUBLISHED
        ).values_list("property_type_id", flat=True)
        plan = build_plan(rows, published)
        self.stdout.write(f"types scanned: {len(rows)}")
        for key, value in sorted(plan.summary().items()):
            self.stdout.write(f"{key}: {value}")
