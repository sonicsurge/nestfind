# Generated manually for PR-9.46 — scout stage notes length bound.
# ADR-010 / PR-9.33: stored text has explicit bounds.
# The model keeps notes as TextField; the database CHECK constraint is added
# here via RunSQL so the enforcement is at the database layer without requiring
# a column-type change.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("scouts", "0009_pr940_erasure_evidence_retention"),
    ]

    operations = [
        migrations.RunSQL(
            sql=(
                "ALTER TABLE scouts_scoutstagelog "
                "ADD CONSTRAINT scout_stage_log_notes_max_2000 "
                "CHECK (char_length(notes) <= 2000);"
            ),
            reverse_sql=(
                "ALTER TABLE scouts_scoutstagelog "
                "DROP CONSTRAINT IF EXISTS scout_stage_log_notes_max_2000;"
            ),
        ),
    ]
