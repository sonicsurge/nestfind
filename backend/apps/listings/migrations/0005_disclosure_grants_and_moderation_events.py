import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("listings", "0004_listing_edit_snapshot"),
    ]

    operations = [
        migrations.CreateModel(
            name="ListingDisclosureGrant",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("scheduled_for", models.DateTimeField()),
                ("issued_at", models.DateTimeField(auto_now_add=True)),
                ("expires_at", models.DateTimeField()),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("revocation_reason", models.TextField(blank=True)),
                ("assigned_scout", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="assigned_listing_disclosure_grants", to=settings.AUTH_USER_MODEL)),
                ("issued_by", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="issued_listing_disclosure_grants", to=settings.AUTH_USER_MODEL)),
                ("listing", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="disclosure_grants", to="listings.listing")),
                ("revoked_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="revoked_listing_disclosure_grants", to=settings.AUTH_USER_MODEL)),
                ("seeker", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="listing_disclosure_grants", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-issued_at"]},
        ),
        migrations.CreateModel(
            name="ListingModerationEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("action", models.CharField(choices=[("approved", "Approved"), ("approved_override", "Approved with override"), ("rejected", "Rejected")], max_length=32)),
                ("checklist", models.JSONField(default=dict)),
                ("finding_categories", models.JSONField(default=list)),
                ("finding_fields", models.JSONField(default=list)),
                ("content_fingerprint", models.CharField(max_length=64)),
                ("override_reason", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("listing", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="moderation_events", to="listings.listing")),
                ("reviewer", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="listing_moderation_events", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="ListingDisclosureAccessEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("decision", models.CharField(choices=[("served", "Served"), ("denied", "Denied"), ("throttled", "Throttled")], max_length=16)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="listing_disclosure_access_events", to=settings.AUTH_USER_MODEL)),
                ("grant", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="access_events", to="listings.listingdisclosuregrant")),
                ("listing", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="disclosure_access_events", to="listings.listing")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddIndex(
            model_name="listingdisclosuregrant",
            index=models.Index(fields=["listing", "seeker", "expires_at"], name="listings_li_listing_dcac75_idx"),
        ),
        migrations.AddIndex(
            model_name="listingdisclosuregrant",
            index=models.Index(fields=["listing", "assigned_scout", "expires_at"], name="listings_li_listing_0487fd_idx"),
        ),
    ]
