"""Unit tests: text extraction for PDF / TXT / Markdown (FR-15..FR-17)."""

from __future__ import annotations

import pytest

from app.core.exceptions import EmptyDocumentError, ExtractionError
from app.services.extraction_service import extract_text
from tests.conftest import make_pdf_with_text, pdf_bytes


class TestPdfExtraction:
    def test_extracts_text_from_single_page(self):
        text = extract_text("doc.pdf", pdf_bytes("Hello DevAssist"))
        assert "Hello DevAssist" in text

    def test_extracts_all_pages_in_order(self):
        data = make_pdf_with_text(["PAGE-ONE", "PAGE-TWO"])
        text = extract_text("doc.pdf", data)
        assert text.index("PAGE-ONE") < text.index("PAGE-TWO")

    def test_malformed_pdf_raises_extraction_error(self):
        with pytest.raises(ExtractionError):
            extract_text("broken.pdf", b"%PDF-1.7\nnot actually a pdf")

    def test_pdf_without_text_raises_empty_document(self):
        # a valid 1-page PDF with no text content
        data = make_pdf_with_text("", pages=1)
        with pytest.raises(EmptyDocumentError):
            extract_text("blank.pdf", data)


class TestTxtExtraction:
    def test_round_trips_utf8(self):
        content = "def hello():\n    return 'héllo ✓'\n"
        assert extract_text("code.txt", content.encode("utf-8")) == content

    def test_invalid_utf8_raises(self):
        with pytest.raises(ExtractionError):
            extract_text("bad.txt", b"\xff\xfe invalid")

    def test_whitespace_only_raises_empty_document(self):
        with pytest.raises(EmptyDocumentError):
            extract_text("blank.txt", b"   \n\t  \n")


class TestMarkdownExtraction:
    def test_preserves_structure_and_code_blocks(self):
        content = (
            "# Title\n\nSome prose.\n\n"
            "```python\nif x < 10:\n    print('small')\n```\n\n"
            "- item one\n- item two\n"
        )
        extracted = extract_text("notes.md", content.encode("utf-8"))
        assert "# Title" in extracted
        assert "```python" in extracted
        assert "print('small')" in extracted
        assert "- item one" in extracted


class TestUnsupported:
    def test_unsupported_extension_raises(self):
        with pytest.raises(ExtractionError):
            extract_text("archive.zip", b"anything")


class TestExtractedTextCap:
    """Audit regression C6 (FR-13/FR-15): extracted text is capped so a
    crafted PDF cannot amplify a small upload into unbounded memory use."""

    def test_plain_text_over_cap_is_rejected(self, monkeypatch):
        from app.services import extraction_service

        monkeypatch.setattr(extraction_service, "MAX_EXTRACTED_TEXT_CHARS", 10)
        with pytest.raises(ExtractionError, match="processing limit"):
            extract_text("big.txt", b"01234567890123456789")

    def test_pdf_over_cap_is_rejected(self, monkeypatch):
        from app.services import extraction_service

        # "Hello DevAssist" is 15 characters — over a 10-character cap.
        monkeypatch.setattr(extraction_service, "MAX_EXTRACTED_TEXT_CHARS", 10)
        with pytest.raises(ExtractionError, match="processing limit"):
            extract_text("big.pdf", pdf_bytes("Hello DevAssist"))

    def test_text_at_cap_is_accepted(self, monkeypatch):
        from app.services import extraction_service

        monkeypatch.setattr(extraction_service, "MAX_EXTRACTED_TEXT_CHARS", 10)
        assert extract_text("exact.txt", b"0123456789") == "0123456789"
