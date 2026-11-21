import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def forwards_viewing_states(apps, schema_editor):
    ViewingRecord = apps.get_model("scouts", "ViewingRecord")
    ScoutBrief = apps.get_model("scouts", "ScoutBrief")
    for viewing in ViewingRecord.objects.all().iterator():
        if viewing.status == "completed":
            if not viewing.evidence_note:
                viewing.evidence_note = "Legacy completed viewing evidence."
            viewing.attended_at = viewing.completed_at or viewing.created_at
            viewing.attended_by_id = viewing.completed_by_id
            if viewing.client_confirmed_at is None:
                viewing.status = "attended"
                viewing.completed_at = None
                viewing.completed_by_id = None
            viewing.save(
                update_fields=[
                    "status",
                    "evidence_note",
                    "attended_at",
                    "attended_by",
                    "completed_at",
                    "completed_by",
                ]
            )
    # Make finance rows satisfy the new check constraints.
    for brief in ScoutBrief.objects.filter(lease_confirmed=False).exclude(
        commission_amount_ksh__isnull=True
    ):
        brief.commission_paid = False
        brief.commission_amount_ksh = None
        brief.save(update_fields=["commission_paid", "commission_amount_ksh"])
    for brief in ScoutBrief.objects.filter(commission_paid=True):
        if brief.commission_amount_ksh is None or brief.commission_amount_ksh <= 0:
            brief.commission_paid = False
            brief.save(update_fields=["commission_paid"])


class Migration(migrations.Migration):
    dependencies = [
        ("scouts", "0006_wave3_viewings_capability_audit"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="viewingrecord",
            name="attended_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="viewingrecord",
            name="attended_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="attended_viewings",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="viewingrecord",
            name="staff_override_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="viewingrecord",
            name="staff_override_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="override_completed_viewings",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="viewingrecord",
            name="staff_override_reason",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AlterField(
            model_name="viewingrecord",
            name="status",
            field=models.CharField(
                choices=[
                    ("scheduled", "Scheduled"),
                    ("attended", "Attended"),
                    ("completed", "Completed"),
                    ("cancelled", "Cancelled"),
                ],
                default="scheduled",
                max_length=16,
            ),
        ),
        migrations.RunPython(forwards_viewing_states, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="scoutbrief",
            constraint=models.CheckConstraint(
                condition=models.Q(commission_amount_ksh__isnull=True)
                | models.Q(lease_confirmed=True),
                name="scout_brief_commission_requires_lease",
            ),
        ),
        migrations.AddConstraint(
            model_name="scoutbrief",
            constraint=models.CheckConstraint(
                condition=models.Q(commission_paid=False)
                | (
                    models.Q(commission_paid=True)
                    & models.Q(lease_confirmed=True)
                    & models.Q(commission_amount_ksh__isnull=False)
                    & models.Q(commission_amount_ksh__gt=0)
                ),
                name="scout_brief_commission_paid_requires_amount",
            ),
        ),
        migrations.AddConstraint(
            model_name="viewingrecord",
            constraint=models.CheckConstraint(
                condition=~models.Q(status="attended")
                | (
                    models.Q(attended_at__isnull=False)
                    & ~models.Q(evidence_note="")
                ),
                name="viewing_attended_requires_evidence",
            ),
        ),
        migrations.AddConstraint(
            model_name="viewingrecord",
            constraint=models.CheckConstraint(
                condition=~models.Q(status="completed")
                | (
                    models.Q(attended_at__isnull=False)
                    & (
                        models.Q(client_confirmed_at__isnull=False)
                        | ~models.Q(staff_override_reason="")
                    )
                ),
                name="viewing_completed_requires_confirm_or_override",
            ),
        ),
    ]
