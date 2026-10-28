"""Defensive media validation and safe private-stream responses."""

from __future__ import annotations

import io
import os
import warnings

from django.conf import settings
from django.core.files.base import ContentFile
from django.http import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError


def _restore_gate_open() -> bool:
    # Keep this import lazy: media helpers are also imported during app setup.
    from apps.lifecycle.services import media_serving_enabled
    return media_serving_enabled()


class MediaValidationError(ValueError):
    """An upload is not safe for the requested media route."""


IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})
DOCUMENT_TYPES = frozenset(
    {
        "application/pdf",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
    }
)
EXTENSION_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".doc": "application/msword",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
}


def _signature_type(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "application/msword"
    if data.startswith(b"PK\x03\x04"):
        return "application/zip"
    return None


def _read_upload(upload) -> bytes:
    size = getattr(upload, "size", None)
    max_bytes = getattr(settings, "MEDIA_MAX_UPLOAD_BYTES", 5 * 1024 * 1024)
    if not isinstance(size, int) or size <= 0:
        raise MediaValidationError("Uploaded file must not be empty.")
    if size > max_bytes:
        raise MediaValidationError("Uploaded file is too large.")
    try:
        upload.seek(0)
        data = upload.read()
        upload.seek(0)
    except (AttributeError, OSError) as exc:
        raise MediaValidationError("Unable to read uploaded file.") from exc
    if not data or len(data) != size:
        raise MediaValidationError("Uploaded file is incomplete.")
    return data


def _validate_image(data: bytes) -> None:
    max_pixels = getattr(settings, "MEDIA_MAX_IMAGE_PIXELS", 30_000_000)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as image:
                image.verify()
            with Image.open(io.BytesIO(data)) as image:
                if image.width * image.height > max_pixels:
                    raise MediaValidationError("Image dimensions are too large.")
                image.load()
    except MediaValidationError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise MediaValidationError("Image content is malformed or unsafe.") from exc


def validate_upload(upload, *, allowed_types: frozenset[str]) -> str:
    """Require declared type, extension, signature, and parser agreement."""
    content_type = (getattr(upload, "content_type", "") or "").lower().strip()
    extension = os.path.splitext(getattr(upload, "name", ""))[1].lower()
    expected_extension_type = EXTENSION_TYPES.get(extension)
    if not content_type or content_type not in allowed_types:
        raise MediaValidationError("Unsupported or missing declared media type.")
    if expected_extension_type != content_type:
        raise MediaValidationError("File extension does not match declared media type.")
    data = _read_upload(upload)
    actual_type = _signature_type(data)
    if content_type in IMAGE_TYPES:
        if actual_type != content_type:
            raise MediaValidationError("Image signature does not match declared media type.")
        _validate_image(data)
    elif content_type == "application/pdf":
        if actual_type != content_type:
            raise MediaValidationError("PDF signature does not match declared media type.")
    elif content_type in {
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }:
        if content_type == "application/msword" and actual_type != content_type:
            raise MediaValidationError("Document signature does not match declared media type.")
        if content_type != "application/msword" and actual_type != "application/zip":
            raise MediaValidationError("Document signature does not match declared media type.")
    elif content_type == "text/plain" and (b"\x00" in data[:8192]):
        raise MediaValidationError("Text file contains binary content.")
    return content_type


def normalize_public_image(upload) -> ContentFile:
    """Re-encode a validated image without metadata into an approved JPEG."""
    validate_upload(upload, allowed_types=IMAGE_TYPES)
    data = _read_upload(upload)
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source).convert("RGBA")
            background = Image.new("RGBA", image.size, (255, 255, 255, 255))
            background.alpha_composite(image)
            output = io.BytesIO()
            background.convert("RGB").save(output, format="JPEG", quality=88, optimize=True)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise MediaValidationError("Image could not be normalized.") from exc
    return ContentFile(output.getvalue(), name="normalized.jpg")


def private_file_response(file_field, *, content_type: str = "application/octet-stream") -> FileResponse:
    """Return an authorised private file with browser-safe response headers."""
    if not _restore_gate_open():
        from django.http import Http404
        raise Http404("Media serving is disabled pending restore reconciliation.")
    filename = os.path.basename(file_field.name) or "download"
    response = FileResponse(
        file_field.open("rb"),
        as_attachment=True,
        filename=filename,
        content_type=content_type,
    )
    response["Cache-Control"] = "private, no-store"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


def safe_image_response(file_field) -> FileResponse:
    """Stream an image after the caller has performed its object-level check."""
    if not _restore_gate_open():
        from django.http import Http404
        raise Http404("Media serving is disabled pending restore reconciliation.")
    response = FileResponse(file_field.open("rb"), content_type="image/jpeg")
    # Both authenticated previews and public derivatives are state-bound URLs.
    # Do not let an intermediary continue serving a photo after revocation.
    response["Cache-Control"] = "private, no-store"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
