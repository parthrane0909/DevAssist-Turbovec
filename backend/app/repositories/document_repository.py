"""In-memory storage for document metadata and chunks (keyed by session)."""

from __future__ import annotations

from app.models.chunk import Chunk
from app.models.document import Document


class DocumentRepository:
    """Session-scoped document/chunk registry.

    Everything lives in process memory; a server restart clears it by design.
    """

    def __init__(self) -> None:
        self._documents: dict[str, dict[str, Document]] = {}
        self._chunks: dict[str, dict[str, list[Chunk]]] = {}
        self._chunks_by_id: dict[str, dict[str, Chunk]] = {}

    # --- writes -----------------------------------------------------------
    def add_document(self, document: Document, chunks: list[Chunk]) -> None:
        docs = self._documents.setdefault(document.session_id, {})
        docs[document.document_id] = document
        self._chunks.setdefault(document.session_id, {})[document.document_id] = chunks
        by_id = self._chunks_by_id.setdefault(document.session_id, {})
        for chunk in chunks:
            by_id[chunk.chunk_id] = chunk

    def remove_document(self, session_id: str, document_id: str) -> bool:
        docs = self._documents.get(session_id, {})
        if document_id not in docs:
            return False
        del docs[document_id]
        for chunk in self._chunks.get(session_id, {}).pop(document_id, []):
            self._chunks_by_id.get(session_id, {}).pop(chunk.chunk_id, None)
        return True

    def remove_session(self, session_id: str) -> None:
        self._documents.pop(session_id, None)
        self._chunks.pop(session_id, None)
        self._chunks_by_id.pop(session_id, None)

    # --- reads ------------------------------------------------------------
    def has_documents(self, session_id: str) -> bool:
        return bool(self._documents.get(session_id))

    def get_document(self, session_id: str, document_id: str) -> Document | None:
        return self._documents.get(session_id, {}).get(document_id)

    def get_chunk(self, session_id: str, chunk_id: str) -> Chunk | None:
        return self._chunks_by_id.get(session_id, {}).get(chunk_id)

    def count_chunks(self, session_id: str) -> int:
        return sum(len(chunks) for chunks in self._chunks.get(session_id, {}).values())
