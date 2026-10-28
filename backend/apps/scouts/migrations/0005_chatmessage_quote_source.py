import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("scouts", "0004_chatmessage_quote_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="chatmessage",
            name="quote_source_type",
            field=models.CharField(
                blank=True,
                choices=[
                    ("chat_message", "Chat message"),
                    ("stage_log", "Stage update"),
                ],
                default="",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="chatmessage",
            name="quoted_stage_log",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="quoted_by_messages",
                to="scouts.scoutstagelog",
            ),
        ),
    ]
