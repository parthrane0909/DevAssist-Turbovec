"""Integration: CRITICAL multi-document regression + transient + error paths.

Real uploads → real embeddings → real TurboVec. No paid calls.
TEST-REG-001 plus FR-007 (no partial searchable docs) + FR-023 (clear) +
FR-047 (GET /documents) + restart-clears (NFR-011).
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import upload

A_TEXT = (
    "Alpha document. Python uses asyncio for concurrency. "
    "The alpha protocol retrieval marker is TURBOVEC-ALPHA-42. "
) * 8

B_TEXT = (
    "Beta document. Rust ownership prevents data races. "
    "The beta protocol retrieval marker is TURBOVEC-BETA-99. "
) * 8


def _search(state, session_id: str, query: str, k: int = 3):
    q = state.embedding_service.embed_query(query)
    return state.vector_service.search(session_id, q, k)


def test_reg001_multiple_documents_then_clear(client: TestClient, state, session_id: str):
    # 1. upload document A
    assert upload(client, session_id, "a.md", A_TEXT.encode()).status_code == 200
    # 2. search content from A
    assert any(r.document_id for r, _ in _search(state, session_id, "alpha protocol retrieval marker"))
    assert any(r.filename == "a.md" for r, _ in _search(state, session_id, "alpha protocol"))
    a_hits_before = _search(state, session_id, "TURBOVEC-ALPHA-42")
    assert a_hits_before, "A retrievable after upload"

    # 3. upload document B
    assert upload(client, session_id, "b.md", B_TEXT.encode()).status_code == 200

    # 4. search content from A again -> A still retrievable (FR-020)
    assert _search(state, session_id, "TURBOVEC-ALPHA-42"), "A still retrievable after B upload"
    assert any(r.filename == "a.md" for r, _ in _search(state, session_id, "alpha protocol"))
    # 5. search content from B -> B retrievable
    assert any(r.filename == "b.md" for r, _ in _search(state, session_id, "TURBOVEC-BETA-99"))

    # filename filtering exact
    only_b = _search(state, session_id, "protocol", k=3)
    filtered = state.vector_service.search(
        session_id, state.embedding_service.embed_query("protocol"), 3, filename="b.md"
    )
    assert filtered and all(r.filename == "b.md" for r, _ in filtered)
    assert only_b  # unfiltered has results

    # GET /documents lists both (FR-047/23)
    docs = client.get("/documents", params={"session_id": session_id}).json()["documents"]
    assert {d["filename"] for d in docs} == {"a.md", "b.md"}

    # 7. clear store (FR-023)
    state.vector_service.clear_session(session_id)
    # 8. no results remain
    assert _search(state, session_id, "alpha") == [] and _search(state, session_id, "beta") == []
    assert state.vector_service.count(session_id) == 0


def test_failed_upload_leaves_nothing_searchable(client: TestClient, state, session_id: str, monkeypatch):
    # embedding failure mid-pipeline -> no partial documents (FR-007/FR-018/FR-043)
    def boom(_texts):
        raise RuntimeError("embedding exploded")

    monkeypatch.setattr(state.embedding_service, "embed", boom)
    resp = upload(client, session_id, "x.txt", b"some programming content about python " * 20)
    assert resp.status_code >= 400
    assert state.vector_service.count(session_id) == 0  # nothing partially indexed
    assert state.document_repository.has_documents(session_id) is False
    assert state.vector_service.get_file_list(session_id) == []


def test_extraction_failure_leaves_nothing_searchable(client: TestClient, state, session_id: str):
    resp = upload(client, session_id, "broken.pdf", b"%PDF-1.4\nnot a real pdf body", "application/pdf")
    assert resp.status_code in (422, 400)
    assert state.vector_service.count(session_id) == 0


def test_oversized_upload_not_processed(client: TestClient, state, session_id: str):
    big = b"a" * (5 * 1024 * 1024 + 1)
    resp = upload(client, session_id, "big.txt", big)
    assert resp.status_code == 413
    assert state.vector_service.count(session_id) == 0


def test_unsupported_extension_rejected(client: TestClient, state, session_id: str):
    resp = upload(client, session_id, "evil.exe", b"MZ\x00\x00binary")
    assert resp.status_code == 415
    assert state.vector_service.count(session_id) == 0


def test_failed_indexing_rolls_back_nothing_searchable(client: TestClient, state, session_id: str, monkeypatch):
    # vector-store commit failure -> rollback; nothing partial (FR-007/FR-043)
    real_index = state.vector_service.index_document

    def fail_after_partial(*args, **kwargs):
        real_index(*args, **kwargs)          # actually index...
        raise RuntimeError("commit exploded")  # ...then fail -> must roll back

    monkeypatch.setattr(state.vector_service, "index_document", fail_after_partial)
    resp = upload(client, session_id, "x.txt", b"python asyncio concurrency content " * 20)
    assert resp.status_code >= 400
    assert state.vector_service.count(session_id) == 0
    assert state.vector_service.get_file_list(session_id) == []
    assert state.document_repository.has_documents(session_id) is False
