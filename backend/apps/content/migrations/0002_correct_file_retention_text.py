"""The privacy page said that removed files stay for 30 days. They never did."""

from django.db import migrations

KEY = "privacy.retention_body"
OLD = (
    "Verification media is retained for 90 days after a final decision. "
    "Chat and listing media are removed 30 days after deletion. Audit "
    "events are retained for two years; backups expire within 30 days."
)
NEW = (
    "Verification media is retained for 90 days after a final decision. "
    "Files of removed chat messages and listing photos are deleted right "
    "away. Audit events are retained for two years. Backups may still hold "
    "copies until they expire, within 30 days."
)


def correct(apps, schema_editor):
    # Text that someone has edited since stays as it is.
    apps.get_model("content", "CopyBlock").objects.filter(key=KEY, text=OLD).update(text=NEW)


class Migration(migrations.Migration):
    dependencies = [("content", "0001_initial")]
    operations = [migrations.RunPython(correct, migrations.RunPython.noop)]
