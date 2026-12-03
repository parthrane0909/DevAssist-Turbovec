"""Unit tests: session lifecycle (FR-80..FR-83)."""

from __future__ import annotations

import uuid

import numpy as np
import pytest

from app.core.exceptions import InvalidSessionError, SessionNotFoundError
from app.models.chunk import Chunk, VectorRecord
from app.models.document import Document
from app.repositories.document_repository import DocumentRepository
from app.repositories.vector_repository import VectorRepository
from app.services.session_service import SessionService


@pytest.fixture()
def repos() -> tuple[DocumentRepository, VectorRepository]:
    return DocumentRepository(), VectorRepository()


@pytest.fixture()
def service(repos) -> SessionService:
    document_repository, vector_repository = repos
    return SessionService(document_repository, vector_repository)


class TestLifecycle:
    def test_create_returns_unique_uuid_session(self, service: SessionService):
        first = service.create()
        second = service.create()
        assert first.session_id != second.session_id
        uuid.UUID(first.session_id)  # valid UUID
        assert service.exists(first.session_id)

    def test_get_valid_session(self, service: SessionService):
        created = service.create()
        assert service.get(created.session_id).session_id == created.session_id

    def test_get_unknown_session_raises(self, service: SessionService):
        with pytest.raises(SessionNotFoundError):
            service.get(str(uuid.uuid4()))

    @pytest.mark.parametrize("bad", [None, "", "not-a-uuid", "12345"])
    def test_get_malformed_session_raises_invalid(self, service: SessionService, bad):
        with pytest.raises(InvalidSessionError):
            service.get(bad)

    def test_exists_handles_malformed_and_missing(self, service: SessionService):
        assert service.exists(None) is False
        assert service.exists("garbage") is False
        assert service.exists(str(uuid.uuid4())) is False
        assert service.exists(service.create().session_id) is True


class TestHistory:
    def test_add_and_read_history(self, service: SessionService):
        session = service.create()
        service.add_message(session.session_id, "user", "hello")
        service.add_message(session.session_id, "assistant", "hi")
        history = service.get_history(session.session_id)
        assert [(m.role, m.content) for m in history] == [
            ("user", "hello"),
            ("assistant", "hi"),
        ]
        assert all(m.session_id == session.session_id for m in history)

    def test_history_is_scoped_per_session(self, service: SessionService):
        a, b = service.create(), service.create()
        service.add_message(a.session_id, "user", "only for a")
        assert service.get_history(b.session_id) == []

    def test_history_for_unknown_session_raises(self, service: SessionService):
        with pytest.raises(SessionNotFoundError):
            service.get_history(str(uuid.uuid4()))


class TestCleanup:
    def test_delete_removes_session_documents_and_vectors(
        self, service: SessionService, repos
    ):
        document_repository, vector_repository = repos
        session = service.create()

        document = Document(session_id=session.session_id, filename="a.txt", file_type="txt")
        chunk = Chunk(
            document_id=document.document_id,
            session_id=session.session_id,
            chunk_index=0,
            text="hello",
        )
        document_repository.add_document(document, [chunk])
        vectors = np.ones((1, 384), dtype=np.float32)  # TurboVec dim=384
        vector_repository.add(
            session.session_id,
            vectors,
            [
                VectorRecord(
                    document_id=document.document_id,
                    session_id=session.session_id,
                    chunk_id=chunk.chunk_id,
                )
            ],
        )

        service.delete(session.session_id)

        with pytest.raises(SessionNotFoundError):
            service.get(session.session_id)
        assert document_repository.has_documents(session.session_id) is False
        assert vector_repository.count(session.session_id) == 0

    def test_delete_unknown_session_raises(self, service: SessionService):
        with pytest.raises(SessionNotFoundError):
            service.delete(str(uuid.uuid4()))
