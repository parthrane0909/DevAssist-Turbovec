"""Upload validation: extension, size, emptiness and content sniffing.

Uploaded content is never executed and never written to disk — it only ever
exists as an in-memory ``bytes`` buffer during processing.
"""

from __future__ import annotations

import os

from app.core.exceptions import (
    EmptyFileError,
    FileTooLargeError,
    InvalidFileContentError,
    InvalidFilenameError,
    UnsupportedFileTypeError,
)

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "pdf",
    ".txt": "txt",
    ".md": "md",
}
PDF_HEADER = b"%PDF-"
# Real PDFs carry the header within the first 1024 bytes.
PDF_HEADER_SEARCH_BYTES = 1024


def normalize_filename(filename: str | None) -> str:
    """Strip any path components and require a bare, non-empty name."""
    if not filename or not filename.strip():
        raise InvalidFilenameError()
    cleaned = os.path.basename(filename.strip())
    if not cleaned or cleaned in {".", ".."}:
        raise InvalidFilenameError()
    return cleaned


def validate_extension(filename: str) -> str:
    """Validate the extension; returns the lower-cased extension (e.g. ``.pdf``)."""
    _, ext = os.path.splitext(filename)
    ext = ext.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError()
    return ext


def validate_payload(data: bytes, max_bytes: int) -> None:
    """Reject empty uploads and files above the configured size limit."""
    if not data:
        raise EmptyFileError()
    if len(data) > max_bytes:
        raise FileTooLargeError(
            f"The uploaded file exceeds the {max_bytes // (1024 * 1024)} MB limit."
        )


def validate_content(filename: str, data: bytes) -> None:
    """Best-effort content validation for the declared extension."""
    ext = os.path.splitext(filename)[1].lower()

    if ext == ".pdf":
        if PDF_HEADER not in data[:PDF_HEADER_SEARCH_BYTES]:
            raise InvalidFileContentError("The file does not contain a valid PDF header.")
        return

    # .txt / .md must be readable text.
    if b"\x00" in data:
        raise InvalidFileContentError("The file appears to be binary, not text.")
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidFileContentError("The file could not be decoded as UTF-8 text.") from exc


def validate_upload(filename: str | None, data: bytes, max_bytes: int) -> str:
    """Run the full validation pipeline; returns the normalized filename."""
    normalized = normalize_filename(filename)
    validate_extension(normalized)
    validate_payload(data, max_bytes)
    validate_content(normalized, data)
    return normalized
