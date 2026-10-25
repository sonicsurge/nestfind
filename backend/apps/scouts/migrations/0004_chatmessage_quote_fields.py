from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("scouts", "0003_chat_thread_message"),
    ]

    operations = [
        migrations.AddField(
            model_name="chatmessage",
            name="quote_body",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="chatmessage",
            name="quote_from",
            field=models.CharField(blank=True, default="", max_length=254),
        ),
    ]
