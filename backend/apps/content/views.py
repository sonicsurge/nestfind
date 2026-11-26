import re
import uuid

from django.db import transaction
from django.utils.text import slugify
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.content.models import (
    CopyBlock,
    LegalParagraph,
    LegalSection,
    UtilityOption,
)

LEGAL_PAGES = {"terms", "privacy", "disclaimer"}
HEADING_MAX = 300
BODY_MAX = 4000
_PLAIN_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _plain(value, *, limit: int) -> str | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text or len(text) > limit or _PLAIN_TEXT.search(text):
        return None
    return text


def _block_payload(block: CopyBlock) -> dict:
    return {
        "key": block.key,
        "text": block.text,
        "locked": block.locked,
        "max_length": block.max_length,
    }


def _section_payload(section: LegalSection) -> dict:
    paragraphs = section.paragraphs.all()
    return {
        "id": str(section.id),
        "page": section.page,
        "heading_key": section.heading.key,
        "heading": section.heading.text,
        "heading_locked": section.heading.locked,
        "heading_max_length": section.heading.max_length,
        "sort_order": section.sort_order,
        "removable": section.removable,
        "paragraphs": [
            {
                "key": paragraph.copy.key,
                "text": paragraph.copy.text,
                "locked": paragraph.copy.locked,
                "max_length": paragraph.copy.max_length,
                "style": paragraph.style,
                "sort_order": paragraph.sort_order,
            }
            for paragraph in paragraphs
        ],
    }


def _delete_if_unused(block: CopyBlock) -> None:
    if block.locked:
        return
    if block.paragraph_links.exists() or block.headed_sections.exists():
        return
    block.delete()


def _utility_key(label: str) -> str:
    base = slugify(label).replace("-", "_")
    base = re.sub(r"[^a-z_]", "", base)
    base = re.sub(r"_+", "_", base).strip("_")[:40]
    if not re.fullmatch(r"[a-z_]{1,40}", base or ""):
        base = "utility"
    candidate = base
    number = 2
    while UtilityOption.objects.filter(key=candidate).exists():
        suffix = f"_{number}"
        candidate = f"{base[: 40 - len(suffix)]}{suffix}"
        number += 1
        if number > 100:
            raise ValueError("Could not allocate a utility key.")
    return candidate


class PublicContentView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        blocks = CopyBlock.objects.all()
        sections = (
            LegalSection.objects.select_related("heading")
            .prefetch_related("paragraphs__copy")
            .order_by("sort_order", "id")
        )
        utilities = UtilityOption.objects.all()
        return Response(
            {
                "blocks": [_block_payload(block) for block in blocks],
                "sections": [_section_payload(section) for section in sections],
                "utilities": [
                    {
                        "key": item.key,
                        "label": item.label,
                        "sort_order": item.sort_order,
                    }
                    for item in utilities
                ],
            }
        )


class AdminCopyBlockView(APIView):
    permission_classes = [IsAdminUser]

    def patch(self, request, key):
        try:
            block = CopyBlock.objects.get(key=key)
        except CopyBlock.DoesNotExist:
            return Response(
                {"detail": "Copy not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if block.locked:
            return Response(
                {"detail": "This text is locked."},
                status=status.HTTP_403_FORBIDDEN,
            )
        text = _plain(request.data.get("text"), limit=block.max_length)
        if text is None:
            return Response(
                {"detail": "Text is required and must be plain."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        block.text = text
        block.updated_by = request.user
        block.save(update_fields=["text", "updated_by", "updated_at"])
        return Response(_block_payload(block))


class AdminLegalSectionListView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        page = request.data.get("page")
        if page not in LEGAL_PAGES:
            return Response(
                {"detail": "Unknown page."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        heading = _plain(request.data.get("heading"), limit=HEADING_MAX)
        body = _plain(request.data.get("body"), limit=BODY_MAX)
        if heading is None or body is None:
            return Response(
                {"detail": "Heading and body are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        token = uuid.uuid4().hex[:12]
        with transaction.atomic():
            heading_block = CopyBlock.objects.create(
                key=f"{page}.custom.{token}.heading",
                text=heading,
                max_length=HEADING_MAX,
                updated_by=request.user,
            )
            body_block = CopyBlock.objects.create(
                key=f"{page}.custom.{token}.body",
                text=body,
                max_length=BODY_MAX,
                updated_by=request.user,
            )
            last = (
                LegalSection.objects.filter(page=page)
                .order_by("-sort_order")
                .first()
            )
            section = LegalSection.objects.create(
                page=page,
                heading=heading_block,
                sort_order=(last.sort_order if last else 0) + 10,
                removable=True,
            )
            LegalParagraph.objects.create(
                section=section,
                copy=body_block,
                sort_order=0,
                style="paragraph",
            )
        section = LegalSection.objects.select_related("heading").prefetch_related(
            "paragraphs__copy"
        ).get(pk=section.pk)
        return Response(_section_payload(section), status=status.HTTP_201_CREATED)


class AdminLegalSectionDetailView(APIView):
    permission_classes = [IsAdminUser]

    def delete(self, request, section_id):
        try:
            section = LegalSection.objects.select_related("heading").prefetch_related(
                "paragraphs__copy"
            ).get(pk=section_id)
        except LegalSection.DoesNotExist:
            return Response(
                {"detail": "Section not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        if not section.removable:
            return Response(
                {"detail": "This section cannot be removed."},
                status=status.HTTP_403_FORBIDDEN,
            )
        copies = [section.heading, *[item.copy for item in section.paragraphs.all()]]
        with transaction.atomic():
            section.delete()
            for block in copies:
                _delete_if_unused(block)
        return Response(status=status.HTTP_204_NO_CONTENT)


class AdminUtilityCreateView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request):
        label = request.data.get("label")
        if not isinstance(label, str):
            return Response(
                {"detail": "Label is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        label = label.strip()
        if not label or len(label) > 80 or _PLAIN_TEXT.search(label):
            return Response(
                {"detail": "Label is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            key = _utility_key(label)
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        last = UtilityOption.objects.order_by("-sort_order").first()
        option = UtilityOption.objects.create(
            key=key,
            label=label,
            sort_order=(last.sort_order if last else 0) + 10,
        )
        return Response(
            {"key": option.key, "label": option.label, "sort_order": option.sort_order},
            status=status.HTTP_201_CREATED,
        )
