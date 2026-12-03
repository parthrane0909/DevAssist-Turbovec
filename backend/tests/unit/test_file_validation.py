"""Unit tests: upload file validation (FR-10..FR-13, AC-04)."""

from __future__ import annotations

import pytest

from app.core.exceptions import (
    EmptyFileError,
    FileTooLargeError,
    InvalidFileContentError,
    InvalidFilenameError,
    UnsupportedFileTypeError,
)
from app.utils.file_validation import (
    normalize_filename,
    validate_content,
    validate_extension,
    validate_payload,
    validate_upload,
)

MAX = 5 * 1024 * 1024


class TestFilename:
    def test_valid_name_passes(self):
        assert normalize_filename("report.pdf") == "report.pdf"

    def test_path_components_are_stripped(self):
        assert normalize_filename("../../etc/passwd.txt") == "passwd.txt"
        assert normalize_filename("/tmp/notes.md") == "notes.md"

    @pytest.mark.parametrize("bad", [None, "", "   ", "..", "/"])
    def test_invalid_names_rejected(self, bad):
        with pytest.raises(InvalidFilenameError):
            normalize_filename(bad)


class TestExtension:
    @pytest.mark.parametrize("ext", [".pdf", ".txt", ".md", ".MD", ".Txt"])
    def test_allowed_extensions(self, ext):
        assert validate_extension(f"doc{ext}") == ext.lower()

    @pytest.mark.parametrize("bad", ["notes.csv", "image.png", "run.exe", "noext", "archive.zip"])
    def test_unsupported_extensions(self, bad):
        with pytest.raises(UnsupportedFileTypeError):
            validate_extension(bad)


class TestPayload:
    def test_empty_file_rejected(self):
        with pytest.raises(EmptyFileError):
            validate_payload(b"", MAX)

    def test_oversized_file_rejected(self):
        with pytest.raises(FileTooLargeError) as exc:
            validate_payload(b"x" * (MAX + 1), MAX)
        assert "MB" in str(exc.value)

    def test_boundary_size_accepted(self):
        validate_payload(b"x" * MAX, MAX)  # exactly at the limit → OK

    def test_normal_size_accepted(self):
        validate_payload(b"hello", MAX)


class TestContent:
    def test_valid_pdf_accepted(self):
        validate_content("a.pdf", b"%PDF-1.7\nsome objects")

    def test_pdf_without_header_rejected(self):
        with pytest.raises(InvalidFileContentError):
            validate_content("a.pdf", b"this is not a pdf at all")

    def test_binary_masquerading_as_txt_rejected(self):
        with pytest.raises(InvalidFileContentError):
            validate_content("a.txt", b"PK\x00\x03binary")

    def test_non_utf8_text_rejected(self):
        with pytest.raises(InvalidFileContentError):
            validate_content("a.txt", b"\xff\xfe\x00bad utf8")

    def test_valid_text_accepted(self):
        validate_content("a.txt", b"plain text")
        validate_content("a.md", b"# Heading\n\n```python\nprint(1)\n```")


class TestFullPipeline:
    def test_valid_upload_returns_normalized_name(self):
        assert validate_upload("notes.txt", b"hello", MAX) == "notes.txt"

    def test_wrong_extension_fails_before_content_checks(self):
        with pytest.raises(UnsupportedFileTypeError):
            validate_upload("malware.exe", b"", MAX)
