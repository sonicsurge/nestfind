from django.db import migrations, models
from django.db.models import Q


def audit_privilege_inconsistencies(apps, schema_editor):
    """Fail closed: never silently escalate or demote mismatched rows."""
    User = apps.get_model("accounts", "User")
    mismatches = User.objects.filter(
        Q(role="admin", is_staff=False)
        | ~Q(role="admin") & Q(is_staff=True)
        | Q(is_superuser=True) & (~Q(role="admin") | Q(is_staff=False))
    ).values_list("email", "role", "is_staff", "is_superuser")
    rows = list(mismatches)
    if not rows:
        return
    sample = ", ".join(
        f"{email}(role={role}, staff={staff}, super={superuser})"
        for email, role, staff, superuser in rows[:10]
    )
    raise RuntimeError(
        "Refusing to add privilege constraints while inconsistent accounts exist. "
        "Repair role/is_staff/is_superuser manually before migrating. "
        f"Found {len(rows)} row(s); sample: {sample}"
    )


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0003_user_auth_version"),
    ]

    operations = [
        migrations.RunPython(audit_privilege_inconsistencies, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=(
                    (Q(role="admin") & Q(is_staff=True))
                    | (~Q(role="admin") & Q(is_staff=False))
                ),
                name="accounts_user_admin_iff_staff",
            ),
        ),
        migrations.AddConstraint(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=(
                    Q(is_superuser=False)
                    | (Q(role="admin") & Q(is_staff=True))
                ),
                name="accounts_user_superuser_requires_admin_staff",
            ),
        ),
    ]
