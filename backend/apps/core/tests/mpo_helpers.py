"""Shared synthetic multi-picture JPEG (MPO) helpers for PR-9.64 tests."""

from __future__ import annotations

from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

MAKE_MARK = b"MakeMarkerR3"


def mpo_bytes(orientation: int | None = None) -> bytes:
    first = Image.new("RGB", (64, 48), (10, 120, 30))
    second = Image.new("RGB", (32, 24), (200, 200, 200))
    exif = Image.Exif()
    exif[0x010F] = MAKE_MARK.decode()
    if orientation:
        exif[0x0112] = orientation
    buf = BytesIO()
    first.save(buf, "MPO", save_all=True, append_images=[second], exif=exif.tobytes())
    data = buf.getvalue()
    assert data.startswith(b"\xff\xd8\xff")
    with Image.open(BytesIO(data)) as probe:
        assert probe.format == "MPO"
    return data


def mpo_jpeg(name: str = "mpo.jpg", orientation: int | None = None) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, mpo_bytes(orientation), content_type="image/jpeg")


def png(name: str = "a.png", size=(16, 16)) -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", size, (1, 2, 3)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def assert_single_frame_clean_jpeg(data: bytes, where: str = "stored") -> None:
    with Image.open(BytesIO(data)) as img:
        assert img.format == "JPEG", f"{where}: format {img.format}"
        assert getattr(img, "n_frames", 1) == 1, f"{where}: multiple frames"
    assert b"Exif\x00\x00" not in data, f"{where}: EXIF APP1"
    assert b"MPF\x00" not in data, f"{where}: MPF APP2"
    assert MAKE_MARK not in data, f"{where}: EXIF Make"
    assert len(data) <= 5 * 1024 * 1024
