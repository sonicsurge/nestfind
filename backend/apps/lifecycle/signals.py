"""Track all file ownership changes before the old field value is lost."""

from django.db.models.signals import post_save, pre_delete, pre_save
from django.dispatch import receiver

from apps.listings.models import ListingPhoto
from apps.scouts.models import ChatMessage
from apps.verification.models import VerificationApplication

from .services import queue_after_commit

FILE_FIELDS = {
    ListingPhoto: (
        ("image", "public"),
        ("quarantine_image", "private"),
        ("normalized_image", "private"),
        ("published_image", "private"),
    ),
    ChatMessage: (("attachment", "private"),),
    VerificationApplication: (
        ("id_front", "private"),
        ("id_back", "private"),
        ("selfie", "private"),
        ("approval_letter", "private"),
    ),
}


def _queue(instance, fields, reason):
    for name, alias in fields:
        value = getattr(instance, name)
        if value and value.name:
            queue_after_commit(
                storage_alias=alias,
                object_key=value.name,
                owner=instance,
                reason=reason,
            )


@receiver(pre_delete, sender=ListingPhoto)
@receiver(pre_delete, sender=ChatMessage)
@receiver(pre_delete, sender=VerificationApplication)
def queue_deleted_owner_blobs(sender, instance, **kwargs):
    _queue(instance, FILE_FIELDS[sender], "owner_deleted")


@receiver(pre_save, sender=ListingPhoto)
@receiver(pre_save, sender=ChatMessage)
@receiver(pre_save, sender=VerificationApplication)
def capture_replaced_blobs(sender, instance, **kwargs):
    if instance._state.adding or not instance.pk:
        return
    old = sender.objects.filter(pk=instance.pk).first()
    if old is None:
        return
    removed = []
    for name, alias in FILE_FIELDS[sender]:
        previous, current = getattr(old, name), getattr(instance, name)
        if (
            previous
            and previous.name
            and previous.name != (current.name if current else "")
        ):
            removed.append((name, alias))
    instance._lifecycle_removed_fields = [
        (getattr(old, name).name, alias) for name, alias in removed
    ]


@receiver(post_save, sender=ListingPhoto)
@receiver(post_save, sender=ChatMessage)
@receiver(post_save, sender=VerificationApplication)
def queue_replaced_blobs(sender, instance, created, **kwargs):
    for key, alias in getattr(instance, "_lifecycle_removed_fields", []):
        queue_after_commit(
            storage_alias=alias,
            object_key=key,
            owner=instance,
            reason="reference_replaced",
        )
