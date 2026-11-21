import hashlib
import hmac

from django.conf import settings
from django.db import migrations, models


def forwards_digest_events(apps, schema_editor):
    BlobDeletionEvent = apps.get_model("lifecycle", "BlobDeletionEvent")
    key = settings.SECRET_KEY.encode("utf-8")
    for event in BlobDeletionEvent.objects.all().iterator():
        raw = getattr(event, "object_key", "") or ""
        digest = (
            hmac.new(
                key,
                f"nestfind-blob:{event.storage_alias}:{raw}".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            if raw
            else ""
        )
        event.object_key_digest = digest
        event.save(update_fields=["object_key_digest"])


class Migration(migrations.Migration):
    dependencies = [
        ("lifecycle", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="blobdeletionevent",
            name="object_key_digest",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.RunPython(forwards_digest_events, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="blobdeletionevent",
            name="object_key",
        ),
        migrations.AlterField(
            model_name="blobdeletionevent",
            name="object_key_digest",
            field=models.CharField(max_length=64),
        ),
        migrations.AddField(
            model_name="blobdeletiontask",
            name="alerted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="blobdeletiontask",
            name="redacted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AlterField(
            model_name="blobdeletiontask",
            name="object_key",
            field=models.CharField(blank=True, default="", max_length=1024),
        ),
        migrations.AlterField(
            model_name="blobdeletiontask",
            name="state",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("deleted", "Deleted"),
                    ("dead_letter", "Dead letter"),
                    ("redacted", "Redacted"),
                ],
                default="pending",
                max_length=16,
            ),
        ),
        migrations.RemoveConstraint(
            model_name="blobdeletiontask",
            name="unique_blob_deletion_key",
        ),
        migrations.AddConstraint(
            model_name="blobdeletiontask",
            constraint=models.UniqueConstraint(
                condition=~models.Q(object_key=""),
                fields=("storage_alias", "object_key"),
                name="unique_blob_deletion_key",
            ),
        ),
    ]
