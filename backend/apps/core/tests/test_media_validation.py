"""PR-9.23 upload parsing corpus for verification and chat documents."""

from __future__ import annotations

import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from pypdf import PdfWriter

from apps.core.media import (
    CHAT_DOCUMENT_TYPES,
    VERIFICATION_TYPES,
    MediaValidationError,
    validate_upload,
)


def _pdf_bytes(*, blank_pages: int = 1) -> bytes:
    writer = PdfWriter()
    for _ in range(blank_pages):
        writer.add_blank_page(width=72, height=72)
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _upload(name: str, data: bytes, content_type: str) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type=content_type)


def _ooxml(name: str, *, content_type: str, entries: dict[str, bytes]) -> SimpleUploadedFile:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for path, payload in entries.items():
            archive.writestr(path, payload)
    return _upload(name, buf.getvalue(), content_type)


def test_verification_accepts_parser_readable_pdf():
    upload = _upload("id.pdf", _pdf_bytes(), "application/pdf")
    assert validate_upload(upload, allowed_types=VERIFICATION_TYPES) == "application/pdf"


def test_verification_rejects_fake_and_polyglot_pdfs():
    with pytest.raises(MediaValidationError):
        validate_upload(
            _upload("bad.pdf", b"%PDF-1.4 fake", "application/pdf"),
            allowed_types=VERIFICATION_TYPES,
        )
    polyglot = _pdf_bytes() + b"PK\x03\x04polyglot"
    with pytest.raises(MediaValidationError, match="polyglot"):
        validate_upload(
            _upload("poly.pdf", polyglot, "application/pdf"),
            allowed_types=VERIFICATION_TYPES,
        )


def test_verification_rejects_encrypted_pdf(monkeypatch):
    class _Encrypted:
        is_encrypted = True
        pages = [object()]

    monkeypatch.setattr("apps.core.media.PdfReader", lambda *a, **k: _Encrypted())
    with pytest.raises(MediaValidationError, match="Encrypted"):
        validate_upload(
            _upload("enc.pdf", _pdf_bytes(), "application/pdf"),
            allowed_types=VERIFICATION_TYPES,
        )


def test_chat_rejects_legacy_ole_doc():
    ole = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64
    with pytest.raises(MediaValidationError):
        validate_upload(
            _upload("legacy.doc", ole, "application/msword"),
            allowed_types=CHAT_DOCUMENT_TYPES | frozenset({"application/msword"}),
        )
    with pytest.raises(MediaValidationError, match="Legacy OLE|extension|Unsupported"):
        validate_upload(
            _upload("legacy.bin", ole, "application/msword"),
            allowed_types=CHAT_DOCUMENT_TYPES | frozenset({"application/msword"}),
        )


def test_chat_accepts_safe_docx_and_rejects_macro_or_traversal():
    content_types = (
        b'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        b'<Override PartName="/word/document.xml" '
        b'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        b"</Types>"
    )
    rels = (
        b'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        b'<Relationship Id="rId1" Type="http://example/officeDocument" Target="word/document.xml"/>'
        b"</Relationships>"
    )
    good = _ooxml(
        "safe.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        entries={
            "[Content_Types].xml": content_types,
            "_rels/.rels": rels,
            "word/document.xml": b"<w:document />",
        },
    )
    assert (
        validate_upload(good, allowed_types=CHAT_DOCUMENT_TYPES)
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

    macro = _ooxml(
        "macro.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        entries={
            "[Content_Types].xml": content_types,
            "word/vbaProject.bin": b"macros",
            "word/document.xml": b"<w:document />",
        },
    )
    with pytest.raises(MediaValidationError, match="Macro"):
        validate_upload(macro, allowed_types=CHAT_DOCUMENT_TYPES)

    traversal = _ooxml(
        "trav.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        entries={
            "[Content_Types].xml": content_types,
            "../evil.txt": b"nope",
            "word/document.xml": b"<w:document />",
        },
    )
    with pytest.raises(MediaValidationError, match="traversal"):
        validate_upload(traversal, allowed_types=CHAT_DOCUMENT_TYPES)

    external = _ooxml(
        "ext.docx",
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        entries={
            "[Content_Types].xml": content_types,
            "_rels/.rels": (
                b'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                b'<Relationship Id="rId1" Type="http://example" Target="https://evil.example" TargetMode="External"/>'
                b"</Relationships>"
            ),
            "word/document.xml": b"<w:document />",
        },
    )
    with pytest.raises(MediaValidationError, match="external"):
        validate_upload(external, allowed_types=CHAT_DOCUMENT_TYPES)


def test_chat_text_must_be_utf8_without_nuls():
    with pytest.raises(MediaValidationError):
        validate_upload(
            _upload("bad.txt", b"hello\x00world", "text/plain"),
            allowed_types=CHAT_DOCUMENT_TYPES,
        )
    assert (
        validate_upload(
            _upload("ok.txt", b"hello nestfind", "text/plain"),
            allowed_types=CHAT_DOCUMENT_TYPES,
        )
        == "text/plain"
    )
