"""Unit tests: TurboVec vector storage, top-k search and session isolation
(FR-33..FR-37, AC-07).

Uses deterministic synthetic embeddings so these tests stay fast and offline.
"""

from __future__ import annotations

import threading
import uuid

import numpy as np
import pytest

from app.core.exceptions import VectorStoreError
from app.models.chunk import Chunk
from app.repositories.vector_repository import VectorRepository
from app.services.vector_service import VectorService

DIMENSION = 384


def normalized_random(count: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    vectors = rng.normal(size=(count, DIMENSION)).astype(np.float32)
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / norms


def sid() -> str:
    return str(uuid.uuid4())


def chunks_for(document_id: str, session_id: str, count: int) -> list[Chunk]:
    return [
        Chunk(
            document_id=document_id,
            session_id=session_id,
            chunk_index=i,
            text=f"chunk {i}",
        )
        for i in range(count)
    ]


@pytest.fixture()
def service() -> VectorService:
    return VectorService(VectorRepository())


class TestAddAndSearch:
    def test_add_then_retrieve_similar_vector(self, service: VectorService):
        session = sid()
        vectors = normalized_random(5, seed=1)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 5), vectors)

        results = service.search(session, vectors[2], top_k=3)
        assert len(results) == 3
        record, score = results[0]
        assert score == pytest.approx(1.0, abs=5e-2)  # 4-bit TurboVec ≈ cosine (GAP-007); no exactness
        assert record.document_id == "doc-a"

    def test_results_sorted_by_descending_similarity(self, service: VectorService):
        session = sid()
        vectors = normalized_random(6, seed=2)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 6), vectors)
        results = service.search(session, vectors[0], top_k=3)
        scores = [score for _, score in results]
        assert scores == sorted(scores, reverse=True)

    def test_top_k_is_capped_at_three(self, service: VectorService):
        session = sid()
        vectors = normalized_random(10, seed=3)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 10), vectors)
        assert len(service.search(session, vectors[0], top_k=3)) == 3
        assert len(service.search(session, vectors[0], top_k=1)) == 1

    def test_search_on_empty_or_unknown_session_returns_nothing(self, service: VectorService):
        assert service.search(sid(), normalized_random(1, seed=4)[0], top_k=3) == []
        assert service.search(sid(), normalized_random(1, seed=5)[0], top_k=0) == []


class TestSessionIsolation:
    def test_session_b_never_sees_session_a_vectors(self, service: VectorService):
        session_a, session_b = sid(), sid()
        vectors = normalized_random(4, seed=6)
        service.index_document(session_a, "doc-a", chunks_for("doc-a", session_a, 4), vectors)
        assert service.has_documents(session_a) is True
        assert service.has_documents(session_b) is False
        assert service.search(session_b, vectors[0], top_k=3) == []

    def test_indexes_are_independent(self, service: VectorService):
        session_a, session_b = sid(), sid()
        vectors_a = normalized_random(3, seed=7)
        vectors_b = normalized_random(3, seed=8)
        service.index_document(session_a, "doc-a", chunks_for("doc-a", session_a, 3), vectors_a)
        service.index_document(session_b, "doc-b", chunks_for("doc-b", session_b, 3), vectors_b)
        assert service.count(session_a) == 3
        assert service.count(session_b) == 3
        results = service.search(session_a, vectors_b[0], top_k=3)
        assert all(record.document_id == "doc-a" for record, _ in results)


class TestEviction:
    def test_remove_document_removes_only_its_vectors(self, service: VectorService):
        session = sid()
        vectors_a = normalized_random(3, seed=9)
        vectors_b = normalized_random(3, seed=10)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 3), vectors_a)
        service.index_document(session, "doc-b", chunks_for("doc-b", session, 3), vectors_b)

        removed = service.remove_document(session, "doc-a")
        assert removed == 3
        assert service.count(session) == 3
        results = service.search(session, vectors_a[0], top_k=3)
        assert all(record.document_id == "doc-b" for record, _ in results)

    def test_remove_unknown_document_is_a_noop(self, service: VectorService):
        session = sid()
        vectors = normalized_random(2, seed=11)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 2), vectors)
        assert service.remove_document(session, "ghost") == 0
        assert service.count(session) == 2

    def test_clear_session_empties_the_index(self, service: VectorService):
        session = sid()
        vectors = normalized_random(4, seed=12)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 4), vectors)
        service.clear_session(session)
        assert service.count(session) == 0
        assert service.search(session, vectors[0], top_k=3) == []


class TestErrors:
    def test_dimension_mismatch_raises(self, service: VectorService):
        session = sid()
        vectors = normalized_random(2, seed=13)
        service.index_document(session, "doc-a", chunks_for("doc-a", session, 2), vectors)
        bad_query = np.ones(64, dtype=np.float32)
        with pytest.raises(VectorStoreError):
            service.search(session, bad_query, top_k=3)

    def test_chunk_vector_count_mismatch_raises(self, service: VectorService):
        session = sid()
        vectors = normalized_random(2, seed=14)
        with pytest.raises(ValueError):
            service.index_document(session, "doc-a", chunks_for("doc-a", session, 3), vectors)


class TestConcurrency:
    """Audit regression C5 (NFR-05): readers share the writer lock, so a
    concurrent upload can never mutate the TurboVec index mid-search or mid-rebuild.
    (Smoke/stress test — asserts no crash, no deadlock, consistent final state.)"""

    def test_concurrent_index_remove_and_search_never_raise(self):
        service = VectorService(VectorRepository())
        session = sid()
        errors: list[BaseException] = []
        barrier = threading.Barrier(4)

        def write_loop(seed: int) -> None:
            try:
                barrier.wait(timeout=10)
                for i in range(40):
                    doc_id = f"doc-{seed}-{i}"
                    vectors = normalized_random(8, seed=seed * 1000 + i)
                    service.index_document(session, doc_id, chunks_for(doc_id, session, 8), vectors)
                    service.remove_document(session, doc_id)  # forces index rebuild
            except BaseException as exc:
                errors.append(exc)

        def read_loop() -> None:
            try:
                query = normalized_random(1, seed=999)[0]
                barrier.wait(timeout=10)
                for _ in range(150):
                    service.search(session, query, top_k=3)
                    service.count(session)
                    service.has_documents(session)
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=write_loop, args=(s,)) for s in (1, 2)]
        threads += [threading.Thread(target=read_loop) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)

        assert not any(thread.is_alive() for thread in threads), "deadlocked"
        assert errors == [], f"concurrent access raised: {errors!r}"
        assert service.count(session) == 0  # every added document was removed
