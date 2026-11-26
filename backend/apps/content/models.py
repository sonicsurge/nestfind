import uuid

from django.conf import settings
from django.db import models


class CopyBlock(models.Model):
    key = models.CharField(max_length=80, unique=True)
    text = models.TextField()
    locked = models.BooleanField(default=False)
    max_length = models.PositiveIntegerField(default=4000)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="edited_copy_blocks",
    )

    class Meta:
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class LegalSection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    page = models.CharField(max_length=32)
    heading = models.ForeignKey(
        CopyBlock,
        on_delete=models.PROTECT,
        related_name="headed_sections",
    )
    sort_order = models.PositiveIntegerField(default=0)
    removable = models.BooleanField(default=False)

    class Meta:
        ordering = ["page", "sort_order", "id"]

    def __str__(self) -> str:
        return f"{self.page}:{self.heading_id}"


class LegalParagraph(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    section = models.ForeignKey(
        LegalSection,
        on_delete=models.CASCADE,
        related_name="paragraphs",
    )
    copy = models.ForeignKey(
        CopyBlock,
        on_delete=models.PROTECT,
        related_name="paragraph_links",
    )
    sort_order = models.PositiveIntegerField(default=0)
    style = models.CharField(max_length=16, default="paragraph")

    class Meta:
        ordering = ["sort_order", "id"]


class UtilityOption(models.Model):
    key = models.CharField(max_length=40, unique=True)
    label = models.CharField(max_length=80)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "label"]

    def __str__(self) -> str:
        return self.label
