"""Application service container built once at startup.

Everything the request layer needs hangs off :class:`AppState`; tests can
construct the same container with an injected mock/replacement LLM service.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.logging import get_logger
from app.repositories.document_repository import DocumentRepository
from app.repositories.vector_repository import VectorRepository
from app.services.document_service import DocumentService
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService, create_llm_service
from app.services.prompt_service import build_messages
from app.services.retrieval_service import RetrievalService
from app.services.session_service import SessionService
from app.services.vector_service import VectorService


@dataclass
class AppState:
    settings: Settings
    session_service: SessionService
    document_repository: DocumentRepository
    vector_repository: VectorRepository
    vector_service: VectorService
    document_service: DocumentService
    embedding_service: EmbeddingService
    retrieval_service: RetrievalService
    llm_service: LLMService

    def build_prompt(self, question: str, chunks) -> list[dict[str, str]]:
        """Assemble the chat prompt with the configured RAG token budget."""
        return build_messages(
            question,
            chunks,
            max_context_tokens=self.settings.max_rag_context_tokens,
        )


def build_state(settings: Settings, llm_service: LLMService | None = None) -> AppState:
    """Wire the dependency graph for the application (or a test)."""
    settings.validate()
    document_repository = DocumentRepository()
    vector_repository = VectorRepository()
    vector_service = VectorService(vector_repository)
    embedding_service = EmbeddingService(settings.embedding_model)
    session_service = SessionService(document_repository, vector_repository)
    document_service = DocumentService(
        settings, document_repository, vector_service, embedding_service
    )
    retrieval_service = RetrievalService(
        settings, embedding_service, vector_service, document_repository
    )
    resolved_llm = llm_service if llm_service is not None else create_llm_service(settings)

    get_logger("devassist.state").info(
        "Application state built (provider=%s, embedding_model=%s)",
        settings.llm_provider,
        settings.embedding_model,
    )
    return AppState(
        settings=settings,
        session_service=session_service,
        document_repository=document_repository,
        vector_repository=vector_repository,
        vector_service=vector_service,
        document_service=document_service,
        embedding_service=embedding_service,
        retrieval_service=retrieval_service,
        llm_service=resolved_llm,
    )
