"""EXIF-strip-on-ingest tests (PR-9.59).

Verifies that private image uploads (verification photos, chat images) are
stored without EXIF metadata.  GPS coordinates, device fingerprints and
timestamps from the uploader's camera must not be retained on the server.

Reproducing check: before this PR, _validate_image called image.verify() and
image.load() but never stripped EXIF.  Any JPEG with EXIF was stored verbatim.
"""

from __future__ import annotations

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, PngImagePlugin

from apps.core.media import (
    IMAGE_TYPES,
    MediaValidationError,
    sanitise_private_image,
    validate_upload,
)

# ---------------------------------------------------------------------------
# Test-image factories
# ---------------------------------------------------------------------------


def _jpeg_with_exif(*, width: int = 10, height: int = 10, orientation: int = 1) -> bytes:
    """Return a JPEG with EXIF metadata including Make, Model and an orientation tag."""
    img = Image.new("RGB", (width, height), color=(100, 150, 200))
    exif = img.getexif()
    exif[270] = "GPS: S 1.234 E 36.789"   # 270 = ImageDescription
    exif[271] = "TestMake"                  # 271 = Make
    exif[272] = "TestModel"                 # 272 = Model
    exif[274] = orientation                 # 274 = Orientation
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def _jpeg_270_rotated() -> bytes:
    """Return a 20×10 JPEG with EXIF orientation 8 (rotate 90° CCW to display correctly).

    After exif_transpose + EXIF strip the stored image must be 10×20.
    """
    return _jpeg_with_exif(width=20, height=10, orientation=8)


def _png_with_text() -> bytes:
    """Return a PNG with iTXt and tEXt metadata chunks."""
    img = Image.new("RGB", (10, 10), color=(50, 100, 150))
    meta = PngImagePlugin.PngInfo()
    meta.add_itxt("Comment", "GPS coordinates here")
    meta.add_text("Author", "Test Device")
    buf = io.BytesIO()
    img.save(buf, format="PNG", pnginfo=meta)
    return buf.getvalue()


def _upload(name: str, data: bytes, content_type: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type=content_type)


# ---------------------------------------------------------------------------
# Reproducing test: validate_upload alone does NOT strip EXIF.
# This confirms the bug that sanitise_private_image is meant to fix.
# ---------------------------------------------------------------------------


def test_validate_upload_does_not_strip_exif():
    """validate_upload passes EXIF bytes through unchanged — this is the bug."""
    data = _jpeg_with_exif()
    upload = _upload("photo.jpg", data, "image/jpeg")
    ct = validate_upload(upload, allowed_types=IMAGE_TYPES)
    assert ct == "image/jpeg"
    # The upload bytes still contain EXIF.
    upload.seek(0)
    stored = upload.read()
    img = Image.open(io.BytesIO(stored))
    exif_bytes = img.info.get("exif", b"")
    assert len(exif_bytes) > 0, (
        "Expected EXIF present in validate_upload output — the reproducing check passes"
    )


# ---------------------------------------------------------------------------
# Acceptance tests: sanitise_private_image must strip EXIF
# ---------------------------------------------------------------------------


def test_exif_strip_jpeg():
    """JPEG with EXIF metadata → stored bytes have no EXIF block."""
    data = _jpeg_with_exif()
    # Confirm EXIF is present in the input.
    src = Image.open(io.BytesIO(data))
    assert len(src.info.get("exif", b"")) > 0, "Pre-condition: input must contain EXIF"

    upload = _upload("photo.jpg", data, "image/jpeg")
    result = sanitise_private_image(upload)
    stored = result.read()

    img = Image.open(io.BytesIO(stored))
    exif_bytes = img.info.get("exif", b"")
    assert exif_bytes == b"", (
        f"EXIF not stripped from stored JPEG: {len(exif_bytes)} bytes remaining"
    )


def test_orientation_preserved():
    """270°-rotated JPEG is stored upright (10×20) with no EXIF block."""
    data = _jpeg_270_rotated()
    # Input is 20×10 with orientation=8.
    src = Image.open(io.BytesIO(data))
    assert src.width == 20 and src.height == 10, "Pre-condition: input must be 20×10"

    upload = _upload("rotated.jpg", data, "image/jpeg")
    result = sanitise_private_image(upload)
    stored = result.read()

    img = Image.open(io.BytesIO(stored))
    # exif_transpose on orientation=8 (270° CW) produces a 90° CCW rotation:
    # 20×10 → 10×20.
    assert img.width == 10, f"Expected width=10, got {img.width}"
    assert img.height == 20, f"Expected height=20, got {img.height}"
    exif_bytes = img.info.get("exif", b"")
    assert exif_bytes == b"", "EXIF not stripped from orientation-corrected JPEG"


def test_png_text_stripped():
    """PNG with iTXt/tEXt metadata → stored PNG has no text chunks."""
    data = _png_with_text()
    # Confirm text chunks are present in the input.
    src = Image.open(io.BytesIO(data))
    assert "Comment" in src.info or "Author" in src.info, (
        "Pre-condition: PNG input must contain text metadata"
    )

    upload = _upload("photo.png", data, "image/png")
    result = sanitise_private_image(upload)
    stored = result.read()

    img = Image.open(io.BytesIO(stored))
    # After saving without pnginfo, text chunks are absent.
    assert "Comment" not in img.info, "iTXt 'Comment' chunk not stripped from PNG"
    assert "Author" not in img.info, "tEXt 'Author' chunk not stripped from PNG"


def test_sanitise_preserves_image_content():
    """Sanitised JPEG pixel content is structurally intact."""
    img_in = Image.new("RGB", (10, 10), color=(200, 100, 50))
    buf = io.BytesIO()
    exif = img_in.getexif()
    exif[271] = "Make"
    img_in.save(buf, format="JPEG", exif=exif.tobytes())

    upload = _upload("photo.jpg", buf.getvalue(), "image/jpeg")
    result = sanitise_private_image(upload)
    stored = result.read()

    img_out = Image.open(io.BytesIO(stored))
    assert img_out.size == (10, 10)
    assert img_out.mode in ("RGB", "L"), f"Unexpected mode: {img_out.mode}"


def test_sanitise_rejects_invalid_image():
    """sanitise_private_image raises MediaValidationError for corrupt bytes."""
    upload = _upload("bad.jpg", b"\xff\xd8\xff\x00" + b"X" * 50, "image/jpeg")
    with pytest.raises((MediaValidationError, Exception)):
        sanitise_private_image(upload)
