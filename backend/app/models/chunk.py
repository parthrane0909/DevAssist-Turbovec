"""Chunk and vector-record entities."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.models.session import new_uuid


@dataclass
class Chunk:
    """A deterministic character-based slice of an extracted document."""

    chunk_id: str = field(default_factory=new_uuid)
    document_id: str = ""
    session_id: str = ""
    chunk_index: int = 0
    text: str = ""
    filename: str = ""  # original document filename (FR-019)


@dataclass
class VectorRecord:
    """Maps one TurboVec vector id to the chunk it represents (FR-019).

    Stored inside the vector store as authoritative metadata; no database is
    used. Minimum metadata: ``chunk_id``, ``document_id``, ``text``,
    ``filename``, ``chunk_index``. ``vector_id`` (unique ``uint64``) reliably
    resolves to this record.
    """

    vector_id: int = -1  # unique uint64 assigned by the vector store; -1 = unassigned
    chunk_id: str = ""
    document_id: str = ""
    session_id: str = ""
    filename: str = ""
    chunk_index: int = 0
    text: str = ""
