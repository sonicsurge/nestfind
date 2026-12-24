"""Defensive media validation and safe private-stream responses."""

from __future__ import annotations

import io
import logging
import os
import shutil
import warnings
import zipfile
from xml.etree import ElementTree

from django.conf import settings
from django.core.files.base import ContentFile
from django.http import FileResponse
from PIL import Image, ImageOps, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from rest_framework.exceptions import APIException

from apps.core.errors import RuleError

logger = logging.getLogger(__name__)


def _restore_gate_open() -> bool:
    # Keep this import lazy: media helpers are also imported during app setup.
    from apps.lifecycle.services import media_serving_enabled

    return media_serving_enabled()


class MediaValidationError(RuleError):
    """An upload is not safe for the requested media route."""


class MediaVolumeFull(APIException):
    """The media volume is below its free-space floor (ADR-011)."""

    status_code = 503
    default_detail = "Uploads are temporarily unavailable. Please try again later."
    default_code = "media_volume_low"


def _probe_for_root(root: str) -> str:
    """Return the nearest existing ancestor of *root* (or '/' if none found)."""
    probe = os.path.abspath(root)
    while not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return "/"
        probe = parent
    return probe


def ensure_disk_headroom() -> None:
    """Refuse a new upload before any write when free space is below the floor.

    Checks the minimum free space across every media volume the app writes
    uploads to: ``MEDIA_ROOT`` and ``PRIVATE_MEDIA_ROOT``.  When both roots
    resolve to the same directory (e.g. a symlink target), the volume is
    measured only once.  Fails closed: raises ``MediaVolumeFull`` when any
    root cannot be measured, or when the minimum free bytes is below the floor.
    """
    floor = int(getattr(settings, "NESTFIND_MEDIA_MIN_FREE_BYTES", 0) or 0)
    if floor <= 0:
        return

    roots: list[str] = []
    for attr in ("MEDIA_ROOT", "PRIVATE_MEDIA_ROOT"):
        value = getattr(settings, attr, None)
        if value:
            roots.append(str(value))
    if not roots:
        raise MediaVolumeFull()

    seen_probes: set[str] = set()
    any_measured = False

    for root in roots:
        probe = _probe_for_root(root)
        # Deduplicate: skip if this exact probe path was already measured.
        try:
            real = os.path.realpath(probe)
        except OSError as exc:
            raise MediaVolumeFull() from exc
        if real in seen_probes:
            continue
        seen_probes.add(real)
        try:
            free = shutil.disk_usage(probe).free
        except OSError as exc:
            raise MediaVolumeFull() from exc
        any_measured = True
        if free < floor:
            raise MediaVolumeFull()

    if not any_measured:
        raise MediaVolumeFull()


# Verification identity documents: JPEG/PNG/PDF only (ADR-011).
VERIFICATION_IMAGE_TYPES = frozenset({"image/jpeg", "image/png"})
VERIFICATION_DOCUMENT_TYPES = frozenset({"application/pdf"})
VERIFICATION_TYPES = VERIFICATION_IMAGE_TYPES | VERIFICATION_DOCUMENT_TYPES

# Listing public derivatives still allow webp sources before JPEG normalize.
IMAGE_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})

# Chat documents: no legacy OLE .doc/.xls (ADR-011).
CHAT_DOCUMENT_TYPES = frozenset(
    {
        "application/pdf",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "text/plain",
    }
)
# Back-compat alias used by older call sites; equals chat document set.
DOCUMENT_TYPES = CHAT_DOCUMENT_TYPES

EXTENSION_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".txt": "text/plain",
}

_OOXML_CONTENT_TYPES = {
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (
        "word/",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml",
    ),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (
        "xl/",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml",
    ),
}

_MACRO_MARKERS = (
    "vbaproject.bin",
    "vbaproject.bin/",
    "macrosheets/",
    "xl/activex/",
)
_RELATIONSHIP_NS = {
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def detect_image_content_type(data: bytes) -> str | None:
    """Return jpeg/png/webp when the bytes match that signature."""
    detected = _signature_type(data)
    if detected in {"image/jpeg", "image/png", "image/webp"}:
        return detected
    return None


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
        return "application/msword"  # OLE compound (legacy .doc/.xls)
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
    max_pixels = getattr(settings, "MEDIA_MAX_IMAGE_PIXELS", 16_000_000)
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
    except (
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
    ) as exc:
        raise MediaValidationError("Image content is malformed or unsafe.") from exc


def _strip_exif(data: bytes) -> bytes:
    """Return image bytes with EXIF and text metadata removed.

    Applies ``ImageOps.exif_transpose`` first so that the physical orientation
    encoded in the EXIF block is preserved after the block itself is stripped.
    Supports JPEG, PNG and WebP.  PNG text chunks (iTXt, tEXt, zTXt) are
    removed by re-saving without ``pnginfo``.

    For true JPEG inputs that do not require orientation correction, the source
    quantisation tables are preserved (``quality="keep"``) to avoid inflating
    low-quality or high-entropy files.  When orientation is corrected the image
    is re-encoded at quality 92.  ``quality="keep"`` must be applied to the
    still-open JPEG source (which carries quantisation tables); it cannot be
    applied to the image returned by ``exif_transpose``, which is a plain
    in-memory copy without format attributes, and Pillow refuses it for any
    source whose format is not ``JPEG``.

    Multi-picture JPEGs (Pillow format ``MPO``: Ultra HDR gain maps, depth or
    stereo captures) are reduced to their first frame and re-encoded at quality
    92 as a single-frame baseline JPEG.  Later frames and the MPF APP2 segment
    are dropped (NF-SEC-067).
    """
    try:
        with Image.open(io.BytesIO(data)) as source:
            fmt = source.format or "JPEG"
            output = io.BytesIO()
            if fmt in ("JPEG", "MPO"):
                # Read EXIF orientation before transposing so we know whether
                # a rotation or flip is actually needed.
                try:
                    orig_orientation = int(source.getexif().get(274, 1) or 1)
                except Exception:
                    orig_orientation = 1
                transposed = orig_orientation not in (None, 1)
                if fmt == "MPO":
                    # Keep only the first frame; quality="keep" is invalid for MPO.
                    source.seek(0)
                    image = ImageOps.exif_transpose(source) if transposed else source
                    image.save(
                        output, format="JPEG", exif=b"", quality=92, optimize=True, comment=b""
                    )
                elif transposed:
                    # Orientation must be baked in; re-encode to embed the new
                    # geometry.  exif=b"" removes the EXIF APP1 marker.
                    # comment=b"" prevents the JPEG COM segment from being copied.
                    image = ImageOps.exif_transpose(source)
                    image.save(
                        output, format="JPEG", exif=b"", quality=92, optimize=True, comment=b""
                    )
                else:
                    # No rotation needed.  Save from the still-open JPEG source
                    # (which carries quantisation tables) so quality="keep"
                    # preserves the source quantisation and does not inflate
                    # low-quality or high-entropy files.
                    # comment=b"" prevents the JPEG COM segment from being copied.
                    source.save(output, format="JPEG", exif=b"", quality="keep", comment=b"")
            elif fmt == "WEBP":
                image = ImageOps.exif_transpose(source)
                image.save(output, format="WEBP", exif=b"")
            else:
                # PNG and others: save without pnginfo to strip
                # iTXt / tEXt / zTXt / EXIF chunks.
                image = ImageOps.exif_transpose(source)
                image.save(output, format=fmt)
        return output.getvalue()
    except MediaValidationError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise MediaValidationError("Image could not be sanitised.") from exc


def sanitise_private_image(upload) -> ContentFile:
    """Validate a private image upload and return sanitised bytes as a ContentFile.

    Strips EXIF metadata (GPS coordinates, device info, timestamps) and applies
    any embedded orientation so stored images are upright without an EXIF block.
    Preserves the original image format.

    For JPEG inputs that require no orientation correction the source
    quantisation tables are preserved (``quality="keep"``) to prevent inflating
    low-quality or high-entropy files.  When orientation is corrected the image
    is re-encoded at quality 92.

    The sanitised output is bounded by the per-file upload limit
    (``MEDIA_MAX_UPLOAD_BYTES``, default 5 MB).  An oversized output raises
    ``MediaValidationError("Image is too large after processing.")``.

    Callers must call this function *before* reserving quota and use the
    returned ``ContentFile.size`` as the reservation amount.  The sanitised
    file is not necessarily the same size as the original.
    """
    validate_upload(upload, allowed_types=VERIFICATION_IMAGE_TYPES | IMAGE_TYPES)
    data = _read_upload(upload)
    sanitised = _strip_exif(data)
    max_bytes = getattr(settings, "MEDIA_MAX_UPLOAD_BYTES", 5 * 1024 * 1024)
    if len(sanitised) > max_bytes:
        raise MediaValidationError("Image is too large after processing.")
    name = getattr(upload, "name", None) or "sanitised"
    return ContentFile(sanitised, name=name)


def _pdf_is_polyglot(data: bytes) -> bool:
    """Reject PDFs that also carry ZIP/OLE/HTML executable polyglot markers."""
    if b"PK\x03\x04" in data:
        return True
    if b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" in data:
        return True
    lowered = data.lower()
    if b"<html" in lowered or b"<script" in lowered:
        return True
    # A second PDF header after the first is a common polyglot/concat trick.
    if data.find(b"%PDF-", 5) != -1:
        return True
    return False


def _validate_pdf(data: bytes) -> None:
    max_pdf_bytes = getattr(settings, "MEDIA_MAX_PDF_BYTES", 5 * 1024 * 1024)
    if len(data) > max_pdf_bytes:
        raise MediaValidationError("PDF file is too large.")
    if _pdf_is_polyglot(data):
        raise MediaValidationError("PDF content is a rejected polyglot.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
    except (PdfReadError, OSError, ValueError) as exc:
        raise MediaValidationError("PDF content is malformed or unreadable.") from exc
    if getattr(reader, "is_encrypted", False):
        raise MediaValidationError("Encrypted PDFs are not allowed.")
    try:
        page_count = len(reader.pages)
    except (PdfReadError, OSError, ValueError, TypeError) as exc:
        raise MediaValidationError("PDF content is malformed or unreadable.") from exc
    if page_count < 1:
        raise MediaValidationError("PDF must contain at least one page.")
    max_pages = getattr(settings, "MEDIA_MAX_PDF_PAGES", 50)
    if page_count > max_pages:
        raise MediaValidationError("PDF has too many pages.")


def _validate_text(data: bytes) -> None:
    if b"\x00" in data[:8192]:
        raise MediaValidationError("Text file contains binary content.")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MediaValidationError("Text file must be valid UTF-8.") from exc


def _validate_ooxml(data: bytes, *, content_type: str) -> None:
    max_uncompressed = getattr(settings, "MEDIA_MAX_OOXML_UNCOMPRESSED_BYTES", 25 * 1024 * 1024)
    max_entries = getattr(settings, "MEDIA_MAX_OOXML_ENTRIES", 2000)
    prefix, main_type = _OOXML_CONTENT_TYPES[content_type]
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if len(infos) > max_entries:
                raise MediaValidationError("Document archive has too many entries.")
            total_uncompressed = 0
            names: list[str] = []
            for info in infos:
                name = info.filename.replace("\\", "/")
                names.append(name)
                if name.startswith("/") or name.startswith("../") or "/../" in name:
                    raise MediaValidationError("Document archive contains traversal paths.")
                if info.file_size < 0 or info.compress_size < 0:
                    raise MediaValidationError("Document archive entry sizes are invalid.")
                total_uncompressed += info.file_size
                if total_uncompressed > max_uncompressed:
                    raise MediaValidationError("Document expands beyond safe limits.")
                lowered = name.lower()
                if any(marker in lowered for marker in _MACRO_MARKERS):
                    raise MediaValidationError("Macro-enabled documents are not allowed.")
            if "[Content_Types].xml" not in names:
                raise MediaValidationError("Document archive is missing content types.")
            content_types_xml = archive.read("[Content_Types].xml")
            if main_type.encode("ascii") not in content_types_xml and not any(
                name.startswith(prefix) for name in names
            ):
                raise MediaValidationError("Document archive type does not match extension.")
            # Reject external relationships (remote targets).
            for name in names:
                if not name.endswith(".rels"):
                    continue
                try:
                    root = ElementTree.fromstring(archive.read(name))
                except (ElementTree.ParseError, KeyError, OSError) as exc:
                    raise MediaValidationError("Document relationships are malformed.") from exc
                for rel in root.findall("pr:Relationship", _RELATIONSHIP_NS):
                    mode = (rel.attrib.get("TargetMode") or "").lower()
                    target = rel.attrib.get("Target") or ""
                    if mode == "external" or target.lower().startswith(
                        ("http://", "https://", "file:", "ftp:")
                    ):
                        raise MediaValidationError(
                            "Documents with external relationships are not allowed."
                        )
    except MediaValidationError:
        raise
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise MediaValidationError("Document archive is malformed or unsafe.") from exc


def coerce_mpo_content_type(upload) -> None:
    """Treat a sniffed-JPEG ``image/mpo`` upload as ``image/jpeg`` (ADR-011).

    Django's ``forms.ImageField`` rewrites ``content_type`` from the Pillow
    format, so a multi-picture JPEG arrives as ``image/mpo``.  Only the in-memory
    upload attribute changes; ``image/mpo`` is never accepted or served.
    """
    declared = (getattr(upload, "content_type", "") or "").lower().strip()
    if declared != "image/mpo":
        return
    try:
        upload.seek(0)
        head = upload.read(3)
        upload.seek(0)
    except (AttributeError, OSError):
        return
    if head == b"\xff\xd8\xff":
        upload.content_type = "image/jpeg"


def validate_upload(upload, *, allowed_types: frozenset[str]) -> str:
    """Require declared type, extension, signature, and parser agreement."""
    content_type = (getattr(upload, "content_type", "") or "").lower().strip()
    extension = os.path.splitext(getattr(upload, "name", ""))[1].lower()
    expected_extension_type = EXTENSION_TYPES.get(extension)
    if not content_type or content_type not in allowed_types:
        raise MediaValidationError("Unsupported or missing declared media type.")
    if expected_extension_type != content_type:
        raise MediaValidationError("File extension does not match declared media type.")
    # Explicitly reject legacy OLE even if a caller widens allowed_types.
    if extension in {".doc", ".xls"} or content_type in {
        "application/msword",
        "application/vnd.ms-excel",
    }:
        raise MediaValidationError("Legacy OLE documents are not allowed.")
    data = _read_upload(upload)
    actual_type = _signature_type(data)
    if content_type in IMAGE_TYPES or content_type in VERIFICATION_IMAGE_TYPES:
        if actual_type != content_type:
            raise MediaValidationError("Image signature does not match declared media type.")
        _validate_image(data)
    elif content_type == "application/pdf":
        if actual_type != content_type:
            raise MediaValidationError("PDF signature does not match declared media type.")
        _validate_pdf(data)
    elif content_type in _OOXML_CONTENT_TYPES:
        if actual_type != "application/zip":
            raise MediaValidationError("Document signature does not match declared media type.")
        _validate_ooxml(data, content_type=content_type)
    elif content_type == "text/plain":
        _validate_text(data)
    else:
        raise MediaValidationError("Unsupported or missing declared media type.")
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


def private_file_response(
    file_obj,
    *,
    content_type: str = "application/octet-stream",
    filename: str = "download",
) -> FileResponse:
    """Return an authorised private file with browser-safe response headers.

    Callers that already opened storage should pass the open file object so
    SERVED audit events can be recorded only after a successful open.
    """
    if not _restore_gate_open():
        from django.http import Http404

        raise Http404("Media serving is disabled pending restore reconciliation.")
    safe_name = os.path.basename(filename) or "download"
    response = FileResponse(
        file_obj,
        as_attachment=True,
        filename=safe_name,
        content_type=content_type,
    )
    response["Cache-Control"] = "private, no-store"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response


def open_private_file(file_field):
    """Open a FileField for streaming; raises OSError/ValueError on failure."""
    if not _restore_gate_open():
        from django.http import Http404

        raise Http404("Media serving is disabled pending restore reconciliation.")
    return file_field.open("rb")


def safe_image_response(file_field) -> FileResponse:
    """Stream an image after the caller has performed its object-level check."""
    if not _restore_gate_open():
        from django.http import Http404

        raise Http404("Media serving is disabled pending restore reconciliation.")
    try:
        fh = file_field.open("rb")
    except FileNotFoundError:
        # The blob was deleted out-of-band (e.g. a revoked derivative whose
        # on_commit cleanup ran between the DB read and this open).  Return 404
        # so callers see a recoverable error rather than a 500 (ADR-012).
        # Log at warning without the storage key to avoid leaking internal paths.
        logger.warning(
            "Public media blob missing at response boundary (field=%s).",
            file_field.field.name,
        )
        from django.http import Http404

        raise Http404("Image not found.")
    response = FileResponse(fh, content_type="image/jpeg")
    # Both authenticated previews and public derivatives are state-bound URLs.
    # Do not let an intermediary continue serving a photo after revocation.
    response["Cache-Control"] = "private, no-store"
    response["Pragma"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    return response
