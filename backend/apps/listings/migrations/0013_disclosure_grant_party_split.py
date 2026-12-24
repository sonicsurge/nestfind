"""ADR-004: split each disclosure grant into a seeker row and a scout row.

Forward: every existing row becomes the seeker row (keeps its id, so access
events that reference it stay valid) and gains a scout row that copies the
viewing context, expiry and revocation state, sharing one ``pair_id``. Access
events written by the assigned scout are re-pointed to the scout row. The
migration revokes nothing new: a scout who was already reassigned keeps the
copied state until expiry (at most seven days) or until the read-time role and
brief-assignment check refuses it.

Reverse: scout-row access events are re-pointed to the seeker row of the same
pair, scout rows are deleted, then the new fields are removed. The merge is
lossy for a pair whose rows diverged (for example, scout row revoked and seeker
row active): the seeker row's state wins.
"""

import uuid

from django.conf import settings
from django.db import migrations, models


def split_grants(apps, schema_editor):
    Grant = apps.get_model("listings", "ListingDisclosureGrant")
    Event = apps.get_model("listings", "ListingDisclosureAccessEvent")
    for original in Grant.objects.all().order_by().iterator():
        pair_id = uuid.uuid4()
        Grant.objects.filter(pk=original.pk).update(party="seeker", pair_id=pair_id)
        scout_row = Grant.objects.create(
            listing_id=original.listing_id,
            seeker_id=original.seeker_id,
            assigned_scout_id=original.assigned_scout_id,
            issued_by_id=original.issued_by_id,
            scheduled_for=original.scheduled_for,
            expires_at=original.expires_at,
            revoked_at=original.revoked_at,
            revoked_by_id=original.revoked_by_id,
            revocation_reason=original.revocation_reason,
            party="scout",
            pair_id=pair_id,
        )
        # issued_at is auto_now_add, so copy it with a follow-up update.
        Grant.objects.filter(pk=scout_row.pk).update(issued_at=original.issued_at)
        if original.assigned_scout_id != original.seeker_id:
            Event.objects.filter(
                grant_id=original.pk, actor_id=original.assigned_scout_id
            ).update(grant_id=scout_row.pk)


def merge_grants(apps, schema_editor):
    Grant = apps.get_model("listings", "ListingDisclosureGrant")
    Event = apps.get_model("listings", "ListingDisclosureAccessEvent")
    for scout_row in Grant.objects.filter(party="scout").order_by().iterator():
        seeker_row = Grant.objects.filter(
            pair_id=scout_row.pair_id, party="seeker"
        ).first()
        if seeker_row is not None:
            Event.objects.filter(grant_id=scout_row.pk).update(grant_id=seeker_row.pk)
            scout_row.delete()


class Migration(migrations.Migration):
    # The data step runs in its own transaction (atomic=True below); Postgres refuses
    # ALTER TABLE while deferred FK trigger events from that step are still pending.
    atomic = False

    dependencies = [
        ("listings", "0012_property_type_moderation"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveIndex(
            model_name="listingdisclosuregrant",
            name="listings_li_listing_dcac75_idx",
        ),
        migrations.RemoveIndex(
            model_name="listingdisclosuregrant",
            name="listings_li_listing_0487fd_idx",
        ),
        migrations.AddField(
            model_name="listingdisclosuregrant",
            name="party",
            field=models.CharField(
                choices=[("seeker", "Seeker"), ("scout", "Scout")],
                default="seeker",
                max_length=8,
            ),
        ),
        migrations.AddField(
            model_name="listingdisclosuregrant",
            name="pair_id",
            field=models.UUIDField(null=True),
        ),
        migrations.RunPython(split_grants, merge_grants, atomic=True),
        migrations.AlterField(
            model_name="listingdisclosuregrant",
            name="pair_id",
            field=models.UUIDField(db_index=True, default=uuid.uuid4),
        ),
        migrations.AddIndex(
            model_name="listingdisclosuregrant",
            index=models.Index(
                fields=["listing", "party", "seeker", "expires_at"],
                name="listings_ld_grant_seeker_idx",
            ),
        ),
        migrations.AddIndex(
            model_name="listingdisclosuregrant",
            index=models.Index(
                fields=["listing", "party", "assigned_scout", "expires_at"],
                name="listings_ld_grant_scout_idx",
            ),
        ),
        migrations.AddConstraint(
            model_name="listingdisclosuregrant",
            constraint=models.CheckConstraint(
                condition=models.Q(("party__in", ["seeker", "scout"])),
                name="listings_ld_grant_party_valid",
            ),
        ),
    ]
