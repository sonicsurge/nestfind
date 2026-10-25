from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("listings", "0003_listing_trust_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="listing",
            name="edit_snapshot",
            field=models.JSONField(blank=True, null=True),
        ),
    ]
