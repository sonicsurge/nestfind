import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def hash_existing_tokens(apps, schema_editor):
    from django.contrib.auth.hashers import make_password
    Brief = apps.get_model("scouts", "ScoutBrief")
    for brief in Brief.objects.exclude(share_token__isnull=True).exclude(share_token="").iterator():
        brief.share_token_prefix = brief.share_token[:16]
        brief.share_token_hash = make_password(brief.share_token)
        brief.save(update_fields=["share_token_prefix", "share_token_hash"])


class Migration(migrations.Migration):
    dependencies = [("scouts", "0005_chatmessage_quote_source"), ("listings", "0007_listingmoderationevent_verification_revoked")]

    operations = [
        migrations.AddField(model_name="scoutbrief", name="guardian_safe_note", field=models.TextField(blank=True, default="")),
        migrations.AddField(model_name="scoutbrief", name="share_token_prefix", field=models.CharField(blank=True, db_index=True, max_length=16)),
        migrations.AddField(model_name="scoutbrief", name="share_token_hash", field=models.CharField(blank=True, max_length=128)),
        migrations.RunPython(hash_existing_tokens, migrations.RunPython.noop),
        migrations.RemoveField(model_name="scoutbrief", name="share_token"),
        migrations.CreateModel(name="ViewingRecord", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
            ("status", models.CharField(choices=[("scheduled", "Scheduled"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="scheduled", max_length=16)),
            ("scheduled_for", models.DateTimeField(blank=True, null=True)), ("completed_at", models.DateTimeField(blank=True, null=True)),
            ("client_confirmed_at", models.DateTimeField(blank=True, null=True)), ("evidence_note", models.TextField(blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("brief", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="viewings", to="scouts.scoutbrief")),
            ("listing", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, to="listings.listing")),
            ("completed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="completed_viewings", to=settings.AUTH_USER_MODEL)),
            ("client_confirmed_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="confirmed_viewings", to=settings.AUTH_USER_MODEL)),
        ]),
        migrations.CreateModel(name="ScoutAuditEvent", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("action", models.CharField(max_length=48)),
            ("old_value", models.JSONField(default=dict)), ("new_value", models.JSONField(default=dict)), ("reason", models.TextField(blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("actor", models.ForeignKey(null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="scout_audit_events", to=settings.AUTH_USER_MODEL)),
            ("brief", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="audit_events", to="scouts.scoutbrief")),
        ]),
    ]
