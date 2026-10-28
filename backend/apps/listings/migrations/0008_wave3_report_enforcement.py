import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("listings", "0007_listingmoderationevent_verification_revoked")]
    operations = [
        migrations.AlterField(model_name="report", name="status", field=models.CharField(choices=[("open", "Open"), ("warned", "Warned"), ("taken_down", "Taken down"), ("dismissed", "Dismissed"), ("restored", "Restored")], default="open", max_length=20)),
        migrations.CreateModel(name="ReportEnforcementEvent", fields=[
            ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)), ("action", models.CharField(max_length=24)), ("reason", models.TextField()), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="report_enforcement_events", to=settings.AUTH_USER_MODEL)),
            ("report", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="enforcement_events", to="listings.report")),
        ]),
    ]
