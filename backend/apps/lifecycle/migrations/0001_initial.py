import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("listings", "0007_listingmoderationevent_verification_revoked"),
        ("scouts", "0005_chatmessage_quote_source"),
        ("verification", "0004_verification_decisions_and_pending_constraint"),
    ]

    operations = [
        migrations.CreateModel(
            name="BlobDeletionTask",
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
                ("storage_alias", models.CharField(max_length=24)),
                ("object_key", models.CharField(max_length=1024)),
                ("owner_kind", models.CharField(blank=True, max_length=80)),
                ("owner_id", models.CharField(blank=True, max_length=64)),
                ("reason", models.CharField(max_length=80)),
                ("attempts", models.PositiveSmallIntegerField(default=0)),
                ("next_attempt_at", models.DateTimeField()),
                (
                    "state",
                    models.CharField(
                        choices=[
                            ("pending", "Pending"),
                            ("deleted", "Deleted"),
                            ("dead_letter", "Dead letter"),
                        ],
                        default="pending",
                        max_length=16,
                    ),
                ),
                ("last_error", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
            ],
            options={
                "indexes": [
                    models.Index(
                        fields=["state", "next_attempt_at"],
                        name="lifecycle_b_state_95718c_idx",
                    )
                ]
            },
        ),
        migrations.CreateModel(
            name="MediaOrphanInventory",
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
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("minimum_age_seconds", models.PositiveIntegerField()),
                ("candidates", models.JSONField(default=list)),
                ("candidate_count", models.PositiveIntegerField(default=0)),
                ("reviewed_at", models.DateTimeField(blank=True, null=True)),
                ("applied_at", models.DateTimeField(blank=True, null=True)),
            ],
        ),
        migrations.CreateModel(
            name="RestoreGate",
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
                ("restore_run_id", models.CharField(max_length=80, unique=True)),
                ("ledger_digest", models.CharField(max_length=64)),
                ("reconciled_at", models.DateTimeField(auto_now_add=True)),
            ],
        ),
        migrations.CreateModel(
            name="LegalHold",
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
                ("reason", models.TextField()),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("renewed_at", models.DateTimeField(blank=True, null=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="created_legal_holds",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="legal_holds",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(
                        fields=["user", "expires_at"],
                        name="lifecycle_l_user_id_9b857c_idx",
                    )
                ],
            },
        ),
        migrations.CreateModel(
            name="AccountErasureRequest",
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
                ("requested_at", models.DateTimeField(auto_now_add=True)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("outcome", models.CharField(default="completed", max_length=24)),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="erasure_requests",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={"ordering": ["-requested_at"]},
        ),
        migrations.CreateModel(
            name="BlobDeletionEvent",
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
                ("storage_alias", models.CharField(max_length=24)),
                ("object_key", models.CharField(max_length=1024)),
                ("attempt", models.PositiveSmallIntegerField(default=0)),
                ("outcome", models.CharField(max_length=24)),
                ("detail", models.CharField(blank=True, max_length=500)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "task",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="events",
                        to="lifecycle.blobdeletiontask",
                    ),
                ),
            ],
            options={"ordering": ["created_at"]},
        ),
        migrations.CreateModel(
            name="ErasureTombstone",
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
                ("subject_digest", models.CharField(max_length=64, unique=True)),
                ("completed_at", models.DateTimeField()),
                ("schema_version", models.PositiveSmallIntegerField(default=1)),
                (
                    "erasure_request",
                    models.OneToOneField(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="tombstone",
                        to="lifecycle.accounterasurerequest",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="blobdeletiontask",
            constraint=models.UniqueConstraint(
                fields=("storage_alias", "object_key"), name="unique_blob_deletion_key"
            ),
        ),
    ]
