"""Document entity."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.models.session import new_uuid, utcnow

STATUS_PROCESSING = "processing"
STATUS_COMPLETED = "completed"
STATUS_FAILED = "failed"


@dataclass
class Document:
    """Metadata for an uploaded document. The file bytes themselves are
    never persisted — only extracted text-derived chunks and vectors."""

    document_id: str = field(default_factory=new_uuid)
    session_id: str = ""
    filename: str = ""
    file_type: str = ""  # "pdf" | "txt" | "md"
    file_size: int = 0  # bytes
    processing_status: str = STATUS_PROCESSING
    created_at: datetime = field(default_factory=utcnow)
