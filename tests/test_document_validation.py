import io
import re

import pytest
from pypdf import PdfWriter

from backend.ingestion.preprocessing import (
    MAX_FILE_BYTES,
    DocumentValidationError,
    prepare_pages,
    validate_upload,
)


def _pdf_bytes(*, encrypted: bool = False, include_page: bool = True) -> bytes:
    writer = PdfWriter()
    if include_page:
        writer.add_blank_page(width=72, height=72)
    if encrypted:
        writer.encrypt("test-password")
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def _damage_startxref_offset(pdf_bytes: bytes) -> bytes:
    """Corrupt only the xref offset; pypdf strict=False should recover the objects."""
    matches = list(re.finditer(rb"startxref\s+\d+", pdf_bytes))
    assert matches, "Generated PDF must contain a startxref section"
    match = matches[-1]
    return pdf_bytes[:match.start()] + b"startxref\n0" + pdf_bytes[match.end():]


def test_valid_pdf_is_accepted_and_prepared():
    content = _pdf_bytes()
    assert validate_upload(content, "valid.pdf") == ".pdf"
    pages = prepare_pages(content, "valid.pdf")
    assert len(pages) == 1
    assert pages[0].page_number == 1


def test_pdf_with_recoverable_xref_offset_is_accepted():
    content = _damage_startxref_offset(_pdf_bytes())
    assert validate_upload(content, "recoverable-xref.pdf") == ".pdf"
    assert len(prepare_pages(content, "recoverable-xref.pdf")) == 1


def test_encrypted_pdf_is_rejected():
    with pytest.raises(DocumentValidationError, match="Password-protected"):
        validate_upload(_pdf_bytes(encrypted=True), "encrypted.pdf")


def test_pdf_without_pages_is_rejected():
    with pytest.raises(DocumentValidationError, match="no pages"):
        validate_upload(_pdf_bytes(include_page=False), "empty-pages.pdf")


@pytest.mark.parametrize(
    ("content", "filename"),
    [
        (b"%PDF-this-is-not-a-valid-pdf", "broken.pdf"),
        (b"PK\\x03\\x04broken", "broken.docx"),
        (bytes([0xff, 0xfe, 0x00]), "bad.txt"),
        (b"", "empty.txt"),
    ],
)
def test_corrupted_or_empty_documents_are_permanent_validation_errors(content, filename):
    with pytest.raises(DocumentValidationError):
        validate_upload(content, filename)


def test_upload_size_limit_is_increased_for_large_documents():
    assert MAX_FILE_BYTES >= 100 * 1024 * 1024
