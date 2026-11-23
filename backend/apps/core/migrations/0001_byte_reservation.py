import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ByteReservation",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "scope",
                    models.CharField(
                        choices=[
                            ("verification", "Verification"),
                            ("listing", "Listing"),
                            ("chat", "Chat"),
                        ],
                        max_length=16,
                    ),
                ),
                ("brief_id", models.UUIDField(blank=True, null=True)),
                ("byte_count", models.PositiveBigIntegerField()),
                ("storage_keys", models.JSONField(blank=True, default=list)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "user",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="byte_reservations",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(fields=["scope", "user"], name="core_bytere_scope_adbea6_idx"),
                    models.Index(
                        fields=["scope", "brief_id"],
                        name="core_bytere_scope_23a7b4_idx",
                    ),
                    models.Index(fields=["created_at"], name="core_bytere_created_735e02_idx"),
                ],
            },
        ),
    ]
