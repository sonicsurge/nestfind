from django.db import migrations, models

from apps.listings.property_type_backfill import build_plan


def backfill(apps, schema_editor):
    PropertyType = apps.get_model("listings", "PropertyType")
    Listing = apps.get_model("listings", "Listing")
    rows = list(
        PropertyType.objects.order_by().values_list(
            "id", "name", "is_system", "created_at"
        )
    )
    published = Listing.objects.filter(status="published").values_list(
        "property_type_id", flat=True
    )
    plan = build_plan(rows, published)
    for duplicate_id, keeper_id in plan.merge_into.items():
        Listing.objects.filter(property_type_id=duplicate_id).update(
            property_type_id=keeper_id
        )
        PropertyType.objects.filter(pk=duplicate_id).delete()
    names = {row[0]: row[1] for row in rows}
    for type_id, status in plan.status_by_id.items():
        name = " ".join(names[type_id].split())
        PropertyType.objects.filter(pk=type_id).update(
            status=status, name=name, normalized_name=name.casefold()
        )


class Migration(migrations.Migration):

    dependencies = [
        ("listings", "0011_pr940_erasure_evidence_retention"),
    ]

    operations = [
        migrations.AddField(
            model_name="propertytype",
            name="status",
            field=models.CharField(
                choices=[
                    ("system", "System"),
                    ("approved", "Approved"),
                    ("pending", "Pending review"),
                    ("rejected", "Rejected"),
                ],
                db_index=True,
                default="approved",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="propertytype",
            name="normalized_name",
            field=models.CharField(default="", editable=False, max_length=100),
            preserve_default=False,
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="propertytype",
            constraint=models.UniqueConstraint(
                fields=("normalized_name",), name="uniq_property_type_normalized_name"
            ),
        ),
    ]
