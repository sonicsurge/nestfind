import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("listings", "0008_wave3_report_enforcement"),
    ]

    operations = [
        migrations.AddField(
            model_name="listing",
            name="student_eligible_override",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="listing",
            name="student_eligibility_reason",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="listing",
            name="student_eligibility_marked_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="listing",
            name="student_eligibility_marked_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="student_eligibility_marks",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AlterField(
            model_name="listingmoderationevent",
            name="action",
            field=models.CharField(
                choices=[
                    ("approved", "Approved"),
                    ("approved_override", "Approved with override"),
                    ("rejected", "Rejected"),
                    ("verification_revoked", "Verification revoked"),
                    ("student_eligibility_lost", "Student eligibility lost"),
                ],
                max_length=32,
            ),
        ),
    ]
