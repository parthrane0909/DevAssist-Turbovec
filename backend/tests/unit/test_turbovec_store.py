"""TurboVec store tests (FR-015..FR-024).

Engine: turbovec.IdMapIndex dim=384 bit_width=4. Synthetic normalized vectors.
Covers init, insertion, retrieval, top-3, filename filter, metadata, clear,
empty, multiple docs, **safe rebuild**, and the CRITICAL regression sequence.
"""

from __future__ import annotations

import uuid

import numpy as np
import pytest
from turbovec import IdMapIndex

from app.core.exceptions import VectorStoreError
from app.models.chunk import Chunk, VectorRecord
from app.repositories.vector_repository import (
    BIT_WIDTH,
    VECTOR_DIMENSION,
    VectorRepository,
)
from app.services.vector_service import VectorService

DIM = 384


def _norm(count: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=(count, DIM)).astype(np.float32)
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def _chunks(doc: str, session: str, n: int, text_prefix: str = "chunk") -> list[Chunk]:
    return [
        Chunk(document_id=doc, session_id=session, chunk_index=i, text=f"{text_prefix} {i}")
        for i in range(n)
    ]


@pytest.fixture()
def service() -> VectorService:
    return VectorService(VectorRepository())


def _sid() -> str:
    return str(uuid.uuid4())


# --- TurboVec initialization ---------------------------------------------

def test_turbovec_initialization_dim_and_bitwidth():
    repo = VectorRepository()
    assert VECTOR_DIMENSION == 384 == DIM
    assert BIT_WIDTH == 4
    assert repo.dimension == 384 and repo.bit_width == 4
    s = _sid()
    assert repo.count(s) == 0 and repo.search(s, _norm(1, 1)[0], 3) == []


def test_uses_turbovec_idmapindex():
    repo = VectorRepository()
    s = _sid()
    repo.add(s, _norm(2, 3), [VectorRecord(session_id=s, chunk_id="a"), VectorRecord(session_id=s, chunk_id="b")])
    # derived index is a real TurboVec IdMapIndex
    session_index = repo._sessions[s]
    assert isinstance(session_index.index, IdMapIndex)
    assert session_index.index.dim == 384 and session_index.index.bit_width == 4


# --- vector insertion + retrieval + top-3 --------------------------------

def test_insertion_retrieval_and_top3(service: VectorService):
    s = _sid()
    v = _norm(10, 5)
    service.index_document(s, "doc", _chunks("doc", s, 10), v, filename="a.txt")
    assert service.count(s) == 10
    results = service.search(s, v[0], top_k=3)
    assert len(results) == 3  # top-3
    scores = [sc for _, sc in results]
    assert scores == sorted(scores, reverse=True)  # best first
    assert all(r.document_id == "doc" for r, _ in results)


def test_top3_fewer_when_less_than_three(service: VectorService):
    s = _sid()
    v = _norm(2, 6)
    service.index_document(s, "doc", _chunks("doc", s, 2), v, filename="a.txt")
    assert len(service.search(s, v[0], top_k=3)) == 2
    assert service.search(s, v[0], top_k=0) == []


def test_empty_index_behavior(service: VectorService):
    s = _sid()
    assert service.search(s, _norm(1, 7)[0], top_k=3) == []
    assert service.count(s) == 0 and service.has_documents(s) is False


# --- metadata consistency -------------------------------------------------

def test_metadata_consistency_and_vector_id_mapping(service: VectorService):
    s = _sid()
    v = _norm(3, 8)
    chunks = _chunks("doc", s, 3, "alpha")
    service.index_document(s, "doc", chunks, v, filename="readme.md")
    rec, _ = service.search(s, v[1], top_k=1)[0]
    assert rec.chunk_id == chunks[rec.chunk_index].chunk_id
    assert rec.document_id == "doc" and rec.session_id == s
    assert rec.filename == "readme.md"
    assert rec.text and isinstance(rec.chunk_index, int)
    assert rec.vector_id >= 0
    repo: VectorRepository = service.repository
    assert repo.get_record(s, rec.vector_id).chunk_id == rec.chunk_id
    # required minimum metadata keys present
    for key in ("chunk_id", "document_id", "text", "filename", "chunk_index"):
        assert hasattr(rec, key)


def test_unique_vector_ids(service: VectorService):
    s = _sid()
    service.index_document(s, "d1", _chunks("d1", s, 3), _norm(3, 9), filename="a")
    service.index_document(s, "d2", _chunks("d2", s, 3), _norm(3, 10), filename="b")
    ids = list(service.repository._sessions[s].entries)
    assert len(ids) == len(set(ids)) == 6


# --- filename filtering ---------------------------------------------------

def test_filename_filtering_exact(service: VectorService):
    s = _sid()
    va, vb = _norm(4, 11), _norm(4, 12)
    service.index_document(s, "doc-a", _chunks("doc-a", s, 4), va, filename="alpha.md")
    service.index_document(s, "doc-b", _chunks("doc-b", s, 4), vb, filename="beta.md")
    # query vector strongly from beta; filter to alpha -> only alpha returned
    res = service.search(s, vb[0], top_k=3, filename="alpha.md")
    assert res and all(r.filename == "alpha.md" for r, _ in res)
    assert all(r.document_id == "doc-a" for r, _ in res)
    # filter to non-existent filename -> empty
    assert service.search(s, vb[0], top_k=3, filename="nope.md") == []
    # exact match (no substring)
    assert service.search(s, va[0], top_k=3, filename="alpha") == []


# --- clear ----------------------------------------------------------------

def test_clear_store(service: VectorService):
    s = _sid()
    service.index_document(s, "doc", _chunks("doc", s, 4), _norm(4, 13), filename="a")
    assert service.count(s) == 4
    service.clear_session(s)
    assert service.count(s) == 0 and service.search(s, _norm(1, 14)[0], 3) == []


# --- index rebuilding (safe; complete; atomic) ---------------------------

def test_rebuild_index_preserves_all_vectors(service: VectorService):
    s = _sid()
    va, vb = _norm(3, 15), _norm(3, 16)
    service.index_document(s, "doc-a", _chunks("doc-a", s, 3), va, filename="a.md")
    # simulate the upgrade-guide bug scenario: search (no pending), then add B
    _ = service.search(s, va[0], top_k=3)
    service.index_document(s, "doc-b", _chunks("doc-b", s, 3), vb, filename="b.md")
    before = service.count(s)
    n = service.rebuild_index(s)
    assert n == before == 6  # rebuilt from COMPLETE collection, not pending-only
    assert service.count(s) == 6
    # both still retrievable after explicit rebuild
    assert any(r.document_id == "doc-a" for r, _ in service.search(s, va[0], 3))
    assert any(r.document_id == "doc-b" for r, _ in service.search(s, vb[0], 3))


def test_remove_document_rebuilds_remaining(service: VectorService):
    s = _sid()
    service.index_document(s, "a", _chunks("a", s, 3), _norm(3, 17), filename="a")
    service.index_document(s, "b", _chunks("b", s, 3), _norm(3, 18), filename="b")
    removed = service.remove_document(s, "a")
    assert removed == 3 and service.count(s) == 3
    assert all(r.document_id == "b" for r, _ in service.search(s, _norm(1, 19)[0], 3))


# --- embedding validation -------------------------------------------------

def test_rejects_nan_inf_dim_and_count(service: VectorService):
    s = _sid()
    chunks = _chunks("doc", s, 2)
    good = _norm(2, 20)
    nan = good.copy(); nan[0, 0] = np.nan
    inf = good.copy(); inf[1, 1] = np.inf
    for bad in (nan, inf):
        with pytest.raises(VectorStoreError):
            service.index_document(s, "doc", chunks, bad, filename="a")
    with pytest.raises(VectorStoreError):  # wrong dimension
        service.index_document(s, "doc", chunks, np.ones((2, 8), np.float32), filename="a")
    with pytest.raises(ValueError):  # count mismatch
        service.index_document(s, "doc", _chunks("doc", s, 3), good, filename="a")
    assert service.count(s) == 0  # nothing partially indexed


def test_nan_query_rejected(service: VectorService):
    s = _sid()
    service.index_document(s, "doc", _chunks("doc", s, 2), _norm(2, 21), filename="a")
    q = _norm(1, 22)[0]; q[0] = np.nan
    with pytest.raises(VectorStoreError):
        service.search(s, q, top_k=3)


# --- CRITICAL REGRESSION TEST (TEST-REG-001) -----------------------------

def test_regression_multiple_documents_and_clear(service: VectorService):
    """Upload A -> search A -> upload B -> search A again -> search B ->
    verify both remain retrievable -> clear -> no results."""
    s = _sid()
    # 1. upload document A (content uniquely about alpha)
    va = _norm(4, 100)
    service.index_document(s, "doc-a", _chunks("doc-a", s, 4, "alpha"), va, filename="a.md")
    # 2. search for content from A
    assert any(r.document_id == "doc-a" for r, _ in service.search(s, va[0], 3))
    # 3. upload document B
    vb = _norm(4, 200)
    service.index_document(s, "doc-b", _chunks("doc-b", s, 4, "beta"), vb, filename="b.md")
    # 4. search for content from A again -> A still present (FR-020; no pending-only rebuild)
    assert any(r.document_id == "doc-a" for r, _ in service.search(s, va[0], 3))
    # 5. search for content from B -> B present
    assert any(r.document_id == "doc-b" for r, _ in service.search(s, vb[0], 3))
    # 6. both retrievable
    assert service.count(s) == 8
    assert {f["document_id"] for f in service.get_file_list(s)} == {"doc-a", "doc-b"}
    # 7. clear store
    service.clear_session(s)
    # 8. no results remain
    assert service.search(s, va[0], 3) == [] and service.search(s, vb[0], 3) == []
    assert service.count(s) == 0
