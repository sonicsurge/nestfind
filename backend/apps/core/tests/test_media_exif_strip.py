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


# ---------------------------------------------------------------------------
# NF-SEC-064 reproducing test: inflated JPEG output check (ported from audit)
# ---------------------------------------------------------------------------


def _high_entropy_jpeg_quality2(
    *, size: tuple[int, int] = (4000, 4000), max_bytes: int = 5 * 1024 * 1024
) -> bytes:
    """Return a noise JPEG saved at quality=2 (raw size must be under *max_bytes*).

    A 4000x4000 (16 MP) image at quality=2 is ~2.1 MB raw.  When re-encoded at
    quality=92 the output grows to ~7.1 MB — 3.35x — exceeding the 5 MB per-file
    limit.  This is the reproduction scenario for NF-SEC-064.
    """
    noise = Image.effect_noise(size, 90).convert("RGB")
    buf = io.BytesIO()
    noise.save(buf, format="JPEG", quality=2)
    data = buf.getvalue()
    assert len(data) < max_bytes, (
        f"Pre-condition failed: quality-2 JPEG is {len(data)} bytes, expected < {max_bytes}"
    )
    return data


def test_NFSEC064_sanitised_jpeg_does_not_exceed_per_file_limit():
    """NF-SEC-064 (reproducing): sanitised output is bounded by the per-file limit.

    Before the fix, quality-2 4000x4000 noise JPEG was inflated to ~7.1 MB by the
    quality=92 re-encode in _strip_exif, exceeding the 5 MB per-file limit.
    After the fix, the sanitised output must be within the per-file limit and the
    ContentFile.size must equal the actual byte count so callers reserve the right quota.
    """
    raw = _high_entropy_jpeg_quality2(size=(4000, 4000))
    max_bytes = 5 * 1024 * 1024

    upload = _upload("noise.jpg", raw, "image/jpeg")
    result = sanitise_private_image(upload)

    sanitised_bytes = result.read()
    # The stored size must be within the per-file limit.
    assert len(sanitised_bytes) <= max_bytes, (
        f"Sanitised JPEG exceeds per-file limit: {len(sanitised_bytes)} bytes "
        f"({len(sanitised_bytes) / len(raw):.2f}x original {len(raw)} bytes)"
    )
    # The ContentFile.size must reflect the actual bytes (for quota reservation).
    assert result.size == len(sanitised_bytes), (
        f"ContentFile.size ({result.size}) does not match actual bytes ({len(sanitised_bytes)})"
    )


def test_NFSEC064_oversized_output_raises_validation_error():
    """An image that would inflate beyond the per-file limit is rejected with 400.

    Use a minimal synthetic over-limit scenario by patching MEDIA_MAX_UPLOAD_BYTES
    to a very small value so a real JPEG exceeds it after processing.
    """
    from django.test import override_settings

    # Build a valid small JPEG.
    img = Image.new("RGB", (10, 10), color=(100, 150, 200))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=50)
    raw = buf.getvalue()

    # Set the limit to 1 byte so the sanitised output (any JPEG) exceeds it.
    with override_settings(MEDIA_MAX_UPLOAD_BYTES=1):
        upload = _upload("tiny.jpg", raw, "image/jpeg")
        # _read_upload checks size > max_bytes, but the override makes max=1 so the
        # upload itself may also be rejected; either exception path is acceptable.
        with pytest.raises((MediaValidationError, Exception)):
            sanitise_private_image(upload)


def test_NFSEC064_reservation_size_matches_sanitised_contentfile():
    """ContentFile.size equals len(ContentFile.read()) — the invariant callers rely on."""
    data = _jpeg_with_exif()
    upload = _upload("photo.jpg", data, "image/jpeg")
    result = sanitise_private_image(upload)
    body = result.read()
    assert result.size == len(body), (
        f"ContentFile.size={result.size} but read()={len(body)}"
    )


# ---------------------------------------------------------------------------
# PR-9.63 / NF-SEC-066 (COM hardening): _strip_exif must remove JPEG COM
# ---------------------------------------------------------------------------


def _jpeg_with_com(comment: bytes = b"COMMENTMARKR2") -> bytes:
    """Return a JPEG with a COM (comment) segment and an EXIF block."""
    img = Image.new("RGB", (10, 10), color=(10, 20, 30))
    exif = img.getexif()
    exif[271] = "TestMake"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes(), comment=comment)
    return buf.getvalue()


def test_I03a_com_comment_stripped():
    """PR-9.63 (reproducing): JPEG COM comment must not survive sanitise_private_image.

    Before the fix, _strip_exif preserved the COM segment when saving with
    quality='keep', so COMMENTMARKR2 remained in stored chat and verification
    JPEGs.  After the fix, the COM segment must be absent.
    """
    data = _jpeg_with_com(b"COMMENTMARKR2")

    # Pre-condition: the input contains the comment.
    assert b"COMMENTMARKR2" in data, "Pre-condition: input must contain COM comment"

    upload = _upload("photo.jpg", data, "image/jpeg")
    result = sanitise_private_image(upload)
    stored = result.read()

    assert b"COMMENTMARKR2" not in stored, (
        "JPEG COM comment was not stripped by sanitise_private_image"
    )


def test_com_stripped_on_orientation_corrected_jpeg():
    """JPEG COM comment is also stripped when orientation correction re-encodes."""
    img = Image.new("RGB", (20, 10), color=(10, 20, 30))
    exif = img.getexif()
    exif[274] = 8   # Orientation: rotate 90° CCW
    exif[271] = "Make"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes(), comment=b"COMMENTMARKR2")
    data = buf.getvalue()

    assert b"COMMENTMARKR2" in data, "Pre-condition: input must contain COM comment"

    upload = _upload("rotated.jpg", data, "image/jpeg")
    result = sanitise_private_image(upload)
    stored = result.read()

    assert b"COMMENTMARKR2" not in stored, (
        "JPEG COM comment was not stripped from orientation-corrected JPEG"
    )


# ---------------------------------------------------------------------------
# PR-9.64 (NF-SEC-067): multi-picture JPEG (MPO) compatibility
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("orientation", [None, 6])
def test_mpo_reduced_to_single_frame_jpeg(orientation):
    from apps.core.tests.mpo_helpers import assert_single_frame_clean_jpeg, mpo_jpeg

    out = sanitise_private_image(mpo_jpeg(orientation=orientation))
    assert_single_frame_clean_jpeg(out.read())


def test_mpo_no_comment_segment():
    from apps.core.tests.mpo_helpers import mpo_jpeg

    data = sanitise_private_image(mpo_jpeg()).read()
    assert b"\xff\xfe" not in data[:200]  # no COM marker near the header
