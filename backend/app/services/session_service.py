"""In-memory chat session lifecycle: create, read, associate, delete."""

from __future__ import annotations

import uuid

from app.core.exceptions import InvalidSessionError, SessionNotFoundError
from app.models.session import ChatMessage, ChatSession
from app.repositories.document_repository import DocumentRepository
from app.repositories.vector_repository import VectorRepository

DEFAULT_SESSION_ID = "00000000-0000-0000-0000-000000000000"


class SessionService:
    """Owns the session registry plus per-session chat history.

    Documents/chunks and TurboVec indexes are keyed by ``session_id`` in their
    own repositories; deleting a session clears all three together.
    """

    def __init__(
        self,
        document_repository: DocumentRepository,
        vector_repository: VectorRepository,
    ) -> None:
        self._sessions: dict[str, ChatSession] = {}
        self._history: dict[str, list[ChatMessage]] = {}
        self.document_repository = document_repository
        self.vector_repository = vector_repository

    # --- lifecycle --------------------------------------------------------
    def create(self) -> ChatSession:
        session = ChatSession()
        self._sessions[session.session_id] = session
        self._history[session.session_id] = []
        return session

    def get(self, session_id: str) -> ChatSession:
        """Validate format and existence; raises typed errors otherwise."""
        parsed = self._parse(session_id)
        session = self._sessions.get(parsed)
        if session is None:
            raise SessionNotFoundError()
        return session

    def get_or_create_default(self) -> ChatSession:
        """Default in-memory session for session-less uploads (original contract)."""
        existing = self._sessions.get(DEFAULT_SESSION_ID)
        if existing is not None:
            return existing
        session = ChatSession(session_id=DEFAULT_SESSION_ID)
        self._sessions[DEFAULT_SESSION_ID] = session
        self._history[DEFAULT_SESSION_ID] = []
        return session

    def exists(self, session_id: str | None) -> bool:
        if not session_id:
            return False
        try:
            parsed = self._parse(session_id)
        except InvalidSessionError:
            return False
        return parsed in self._sessions

    def delete(self, session_id: str) -> None:
        """Remove the session with its documents, chunks and vectors."""
        session = self.get(session_id)
        self.document_repository.remove_session(session.session_id)
        self.vector_repository.clear_session(session.session_id)
        self._sessions.pop(session.session_id, None)
        self._history.pop(session.session_id, None)

    # --- history ----------------------------------------------------------
    def add_message(self, session_id: str, role: str, content: str) -> ChatMessage:
        self.get(session_id)  # validates
        message = ChatMessage(session_id=session_id, role=role, content=content)
        self._history.setdefault(session_id, []).append(message)
        return message

    def get_history(self, session_id: str) -> list[ChatMessage]:
        self.get(session_id)  # validates
        return list(self._history.get(session_id, []))

    @staticmethod
    def _parse(session_id: str | None) -> str:
        if not session_id:
            raise InvalidSessionError()
        try:
            return str(uuid.UUID(session_id))
        except (ValueError, AttributeError, TypeError) as exc:
            raise InvalidSessionError() from exc
