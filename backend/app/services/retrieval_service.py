"""Session-scoped retrieval: query embedding → top-k TurboVec search → chunks."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.repositories.document_repository import DocumentRepository
from app.services.embedding_service import EmbeddingService
from app.services.vector_service import VectorService


@dataclass(frozen=True)
class RetrievedChunk:
    """A relevance-ranked chunk with its source metadata."""

    chunk_id: str
    document_id: str
    session_id: str
    chunk_index: int
    filename: str
    text: str
    score: float


class RetrievalService:
    """Retrieve at most ``TOP_K`` chunks from the caller's own session only."""

    def __init__(
        self,
        settings: Settings,
        embedding_service: EmbeddingService,
        vector_service: VectorService,
        document_repository: DocumentRepository,
    ) -> None:
        self.settings = settings
        self.embedding_service = embedding_service
        self.vector_service = vector_service
        self.document_repository = document_repository

    def retrieve(
        self, session_id: str, query: str, filename: str | None = None
    ) -> list[RetrievedChunk]:
        """Return relevant chunks for ``query`` (empty list when nothing indexed).

        Optional exact ``filename`` filter (FR-010): unrelated documents never
        appear. Chunk text/filename fall back to the vector store's own
        authoritative metadata (FR-019) if the document repo has no entry.
        """
        if not self.document_repository.has_documents(session_id):
            return []

        query_vector = self.embedding_service.embed_query(query)
        hits = self.vector_service.search(
            session_id, query_vector, self.settings.top_k, filename=filename
        )

        results: list[RetrievedChunk] = []
        for record, score in hits:
            chunk = self.document_repository.get_chunk(session_id, record.chunk_id)
            document = self.document_repository.get_document(session_id, record.document_id)
            chunk_id = chunk.chunk_id if chunk else record.chunk_id
            document_id = chunk.document_id if chunk else record.document_id
            chunk_index = chunk.chunk_index if chunk else record.chunk_index
            text = chunk.text if chunk else record.text
            filename_out = (
                document.filename
                if document
                else (record.filename or "unknown")
            )
            results.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    document_id=document_id,
                    session_id=session_id,
                    chunk_index=chunk_index,
                    filename=filename_out,
                    text=text,
                    score=score,
                )
            )
        return results[: self.settings.top_k]
