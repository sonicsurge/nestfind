from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("listings", "0006_listingphoto_normalized_image_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="listingmoderationevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("approved", "Approved"),
                    ("approved_override", "Approved with override"),
                    ("rejected", "Rejected"),
                    ("verification_revoked", "Verification revoked"),
                ],
                max_length=32,
            ),
        ),
    ]
