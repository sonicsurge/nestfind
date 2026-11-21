from django.db import migrations, models


def clear_legacy_public_guardian_notes(apps, schema_editor):
    ScoutBrief = apps.get_model("scouts", "ScoutBrief")
    # Free-text public notes must leave the share projection (PR-9.25).
    ScoutBrief.objects.exclude(guardian_safe_note="").update(guardian_safe_note="")


class Migration(migrations.Migration):
    dependencies = [
        ("scouts", "0007_pr924_viewing_finance_state"),
    ]

    operations = [
        migrations.AddField(
            model_name="scoutbrief",
            name="guardian_update_code",
            field=models.CharField(
                blank=True,
                choices=[
                    ("search_started", "Search started"),
                    ("homes_shortlisted", "Homes shortlisted"),
                    ("viewing_scheduled", "Viewing scheduled"),
                    ("viewing_completed", "Viewing completed"),
                    ("negotiation_in_progress", "Negotiation in progress"),
                    ("documentation_in_progress", "Documentation in progress"),
                    ("search_completed", "Search completed"),
                ],
                default="",
                max_length=40,
            ),
        ),
        migrations.RunPython(
            clear_legacy_public_guardian_notes, migrations.RunPython.noop
        ),
        migrations.AlterField(
            model_name="chatmessage",
            name="location_label",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
    ]
