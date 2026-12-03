"""Domain-level vector operations on top of :class:`VectorRepository`.

Turns ``(session, document, chunks, embeddings)`` into TurboVec records
(FR-019 metadata incl. filename + chunk_index + text) and provides
session-scoped search (optional exact filename filter), eviction, clear, file
listing, and safe index rebuild. Vector-store responsibilities stay isolated
from FastAPI routes.
"""

from __future__ import annotations

import numpy as np

from app.models.chunk import Chunk, VectorRecord
from app.repositories.vector_repository import VectorRepository

ScoredRecord = tuple[VectorRecord, float]


class VectorService:
    def __init__(self, repository: VectorRepository) -> None:
        self.repository = repository

    # --- writes -----------------------------------------------------------
    def index_document(
        self,
        session_id: str,
        document_id: str,
        chunks: list[Chunk],
        embeddings: np.ndarray,
        filename: str = "",
    ) -> int:
        """Add one document's chunks atomically; returns vectors added.

        Staged + committed by the caller (FR-007/FR-018); embedding count must
        equal chunk count. ``filename`` recorded as chunk metadata (FR-019) and
        used for exact filename filtering (FR-010).
        """
        if len(chunks) != embeddings.shape[0]:
            raise ValueError("chunks and embeddings must have the same length.")
        records = [
            VectorRecord(
                chunk_id=chunk.chunk_id,
                document_id=document_id,
                session_id=session_id,
                filename=filename or chunk.filename,
                chunk_index=chunk.chunk_index,
                text=chunk.text,
            )
            for chunk in chunks
        ]
        self.repository.add(session_id, embeddings, records)
        return len(records)

    def add_document(
        self,
        session_id: str,
        document_id: str,
        chunks: list[Chunk],
        embeddings: np.ndarray,
        filename: str = "",
    ) -> int:
        """Alias for :meth:`index_document` (FR-017 suggested name)."""
        return self.index_document(session_id, document_id, chunks, embeddings, filename)

    def remove_document(self, session_id: str, document_id: str) -> int:
        """Evict a document's vectors (safe atomic rebuild)."""
        return self.repository.remove_document(session_id, document_id)

    def clear_session(self, session_id: str) -> None:
        self.repository.clear_session(session_id)

    def clear(self) -> None:
        """Clear the whole vector store (FR-023)."""
        self.repository.clear()

    def rebuild_index(self, session_id: str | None = None) -> int:
        """Rebuild from the complete authoritative collection; atomic (FR-020)."""
        return self.repository.rebuild_index(session_id)

    # --- reads ------------------------------------------------------------
    def search(
        self,
        session_id: str,
        query_vector: np.ndarray,
        top_k: int,
        filename: str | None = None,
    ) -> list[ScoredRecord]:
        """Top-``top_k`` records best-first; optional exact filename filter (FR-010/21)."""
        if top_k <= 0:
            return []
        return self.repository.search(session_id, query_vector, top_k, filename=filename)

    def get_file_list(self, session_id: str | None = None) -> list[dict]:
        """Indexed documents/files (FR-023)."""
        return self.repository.get_file_list(session_id)

    def has_documents(self, session_id: str) -> bool:
        return self.repository.has_session(session_id)

    def count(self, session_id: str) -> int:
        return self.repository.count(session_id)
