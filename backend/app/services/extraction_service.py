"""Text extraction for the three supported formats.

PDF      → pypdf (all pages, reading order)
TXT / MD → UTF-8 decode of the original content (Markdown structure kept)

OCR is out of MVP scope. Extracted text is returned as a plain string; the
original bytes are never written to disk.
"""

from __future__ import annotations

import io
import os

from pypdf import PdfReader

from app.core.exceptions import EmptyDocumentError, ExtractionError

PDF_EXT = ".pdf"
TEXT_EXTENSIONS = {".txt", ".md"}

# Resource guard (FR-13 content validation): a crafted ≤5 MiB PDF can
# decompress (zlib) into far more text than the upload size suggests. The cap
# is deliberately generous — twice the largest possible text-file upload
# (5 MiB read limit) — so no legitimate document is rejected, while a
# decompression bomb fails fast with a typed 422 instead of exhausting memory.
# Plain-text files can never reach it (the route reads at most 5 MiB + 1 B).
MAX_EXTRACTED_TEXT_CHARS = 10_000_000


def extract_text(filename: str, data: bytes) -> str:
    """Extract document text; raises typed errors for unreadable/empty files."""
    ext = os.path.splitext(filename)[1].lower()
    if ext == PDF_EXT:
        return _extract_pdf(data)
    if ext in TEXT_EXTENSIONS:
        return _extract_plain_text(data)
    raise ExtractionError(f"Unsupported file type for extraction: {ext or '(none)'}")


def _too_large() -> ExtractionError:
    return ExtractionError(
        "The extracted document text exceeds the 10,000,000-character "
        "processing limit and cannot be indexed."
    )


def _extract_pdf(data: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("The PDF is password-protected and cannot be read.")
        # Accumulate page by page so the cap bounds peak memory instead of
        # joining every page first and checking afterwards.
        pages: list[str] = []
        total_chars = 0
        for page in reader.pages:
            page_text = page.extract_text() or ""
            total_chars += len(page_text)
            if total_chars > MAX_EXTRACTED_TEXT_CHARS:
                raise _too_large()
            pages.append(page_text)
    except ExtractionError:
        raise
    except Exception as exc:  # malformed/unsupported PDF structure
        raise ExtractionError("The PDF file is malformed and could not be read.") from exc

    text = "\n".join(pages).strip()
    if not text:
        raise EmptyDocumentError()
    return text


def _extract_plain_text(data: bytes) -> str:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ExtractionError("The file could not be decoded as UTF-8 text.") from exc
    if len(text) > MAX_EXTRACTED_TEXT_CHARS:
        raise _too_large()
    if not text.strip():
        raise EmptyDocumentError()
    return text
